"""회의 녹음 → 전사 → 회의록 작성을 한 번에 돌리는 명령.

    meeting toggle    녹음 중이 아니면 시작, 녹음 중이면 끝내고 회의록까지 만든다 (단축키에 연결하는 명령)
    meeting start     녹음 시작
    meeting stop      녹음 종료 + 오디오 설정 복원 + 뒤에서 전사·회의록 작성
    meeting status    지금 상태 보기
    meeting restore   오디오 설정만 평소 상태로 되돌리기 (녹음이 비정상 종료됐을 때)
    meeting hotkey install|uninstall|status|test   전역 단축키 등록·해제 (hotkey.py 참고)
    meeting process <녹음 이름> [시작시각]   이미 있는 녹음으로 전사·회의록만 다시 만들기
                      (녹음 이름 = recordings/2026-11-30_143700 처럼 .me.flac 앞부분)

[전체 흐름]
start : 평소 오디오 상태 저장 → 회의 상태로 전환 → 녹음 시작
stop  : 녹음 종료 → 평소 상태로 복원 → process 를 뒤에서 실행
process: 두 줄 전사 → 시간순 합치기 → AI 에이전트로 회의록 작성 → output_dir 에 md 저장

전사와 회의록 작성은 몇 분에서 십몇 분이 걸려서 stop 과 분리해 뒤에서 돌린다.
진행 상황은 맥 알림으로 알려준다.
"""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime
from pathlib import Path

import audio_state
import config
import hotkey
import minutes
import recorder
import transcribe


def notify(message: str) -> None:
    print(message)
    script = 'display notification (item 1 of argv) with title "Meeting Recorder"'
    subprocess.run(["/usr/bin/osascript", "-e", f"on run argv\n{script}\nend run", message],
                   capture_output=True)


def start() -> int:
    if recorder.is_recording():
        notify("이미 녹음 중입니다.")
        return 1
    missing = config.missing_requirements()
    if missing:
        notify("시작할 수 없습니다. " + " ".join(missing))
        return 1
    try:
        meeting = audio_state.enter_meeting()
        recorder.start(meeting["input_name"])
    except (audio_state.AudioStateError, recorder.RecorderError) as error:
        # 중간에 실패하면 오디오가 회의 상태로 남지 않게 바로 되돌린다.
        if config.MEETING_STATE.exists():
            audio_state.restore_normal()
        notify(f"녹음 시작 실패: {error}")
        return 1
    notify(f"녹음 시작. 듣기: {meeting['listen_name']} / 마이크: {meeting['input_name']}"
           + (" / " + meeting["mic_fallback"] if "mic_fallback" in meeting else ""))
    return 0


def stop() -> int:
    if not config.SESSION.exists():
        notify("녹음 중이 아닙니다.")
        return 1
    session = recorder.stop()
    problems = audio_state.restore_normal()
    notify("녹음 종료. 전사와 회의록 작성을 시작합니다." + (" " + " ".join(problems) if problems else ""))

    with open(session["base"] + ".process.log", "w") as log_file:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "process",
                          session["base"], session["started_at"]],
                         stdout=log_file, stderr=log_file, start_new_session=True)
    return 0


def process(base: Path, started_at: datetime) -> int:
    try:
        utterances, warnings = transcribe.transcribe(base)
    except Exception as error:  # 전사 단계의 어떤 실패든 사용자에게 알리고 끝낸다 (녹음 원본은 남아 있다)
        notify(f"전사 실패: {error}. 녹음 파일은 남아 있습니다: {base.name}")
        return 1
    transcript = transcribe.to_markdown(utterances)

    if utterances:
        try:
            body = minutes.write_minutes(transcript)
        except minutes.MinutesError as error:
            body = "## 회의록 작성 실패\n" + str(error) + "\n\n아래 전사 원문은 정상입니다. `meeting process` 로 다시 만들 수 있습니다."
            warnings.append("회의록 작성에 실패해 전사 원문만 저장했습니다.")
    else:
        body = "## 회의록 없음\n전사된 말소리가 없습니다."

    duration_min = (utterances[-1]["end_ms"] // 60000 + 1) if utterances else 0
    header = [
        f"# 회의록 {started_at:%Y-%m-%d}",
        "",
        f"- 시작: {started_at:%Y-%m-%d %H:%M}",
        f"- 길이: 약 {duration_min}분",
        f"- 화자 표시: **{config.MY_NAME}** = 내 마이크, **{config.OTHERS_NAME}** = 나머지 참석자 전원(구분 안 됨)",
        f"- 녹음 원본: `{base}.me.flac`, `{base}.others.flac`",
    ]
    if warnings:
        header += ["", "> ⚠️ " + " / ".join(warnings)]
    document = "\n".join(header) + "\n\n" + body + "\n\n---\n\n## 전사 원문\n\n" + (transcript or "(없음)") + "\n"

    output = config.OUTPUT_DIR / f"회의록_{started_at:%Y-%m-%d_%H%M}.md"
    output.write_text(document)
    notify(f"회의록 완성: {output}" + (" (경고 있음)" if warnings else ""))
    return 0


def status() -> int:
    for problem in config.missing_requirements():
        print("준비 안 됨:", problem)
    print("녹음 중" if recorder.is_recording() else "녹음 중 아님")
    print("현재 오디오:", audio_state.current())
    for label, path in (("평소 상태", config.NORMAL_STATE), ("회의 상태", config.MEETING_STATE)):
        print(f"{label}:", path.read_text().replace("\n", " ") if path.exists() else "(저장된 것 없음)")
    print(hotkey.status())
    return 0


def hotkey_command(action: str) -> int:
    actions = {"install": hotkey.install, "uninstall": hotkey.uninstall,
               "status": hotkey.status, "test": hotkey.test}
    if action not in actions:
        print("사용법: meeting hotkey install|uninstall|status|test")
        return 2
    try:
        print(actions[action]())
    except hotkey.HotkeyError as error:
        print(error)
        return 1
    return 0


def restore() -> int:
    problems = audio_state.restore_normal()
    notify("오디오 설정을 평소 상태로 되돌렸습니다." + (" " + " ".join(problems) if problems else ""))
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "toggle"
    if command == "toggle":
        return stop() if config.SESSION.exists() else start()
    if command == "start":
        return start()
    if command == "stop":
        return stop()
    if command == "status":
        return status()
    if command == "restore":
        return restore()
    if command == "hotkey":
        return hotkey_command(argv[2] if len(argv) > 2 else "status")
    if command == "process" and len(argv) >= 3:
        base = Path(argv[2]).resolve()
        if len(argv) > 3:
            started = datetime.fromisoformat(argv[3])
        else:
            started = datetime.strptime(base.name, "%Y-%m-%d_%H%M%S")  # 파일 이름이 곧 시작 시각
        return process(base, started)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
