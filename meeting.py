"""회의 녹음 → 전사 → 회의록 작성을 한 번에 돌리는 명령.

    meeting toggle     녹음 중이 아니면 시작, 녹음 중이면 끝내고 회의록까지 만든다 (단축키가 부르는 명령)
    meeting start      녹음 시작
    meeting stop       녹음 종료 + 오디오 설정 복원 + 뒤에서 전사·회의록 작성
    meeting status     지금 상태 보기
    meeting restore    오디오 설정만 평소 상태로 되돌리기 (녹음이 비정상 종료됐을 때)
    meeting install    메뉴 막대 앱 설치 (전역 단축키 + 상태 아이콘). uninstall 로 해제 (menubar.py 참고)
    meeting press      단축키를 누른 것과 같은 신호 보내기 (설치 확인용)
    meeting voice setup|add|list|remove   '상대' 쪽을 사람별로 나누기 위한 목소리 견본 관리 (voices.py 참고)
    meeting info       현재 설정을 JSON 으로 출력 (메뉴 막대 앱이 읽는다)
    meeting process <녹음 이름> [시작시각]   이미 있는 녹음으로 전사·회의록만 다시 만들기
                       (녹음 이름 = recordings/2026-11-30_143700 처럼 .me.flac 앞부분)

[전체 흐름]
start : 평소 오디오 상태 저장 → 회의 상태로 전환 → 녹음 시작
stop  : 녹음 종료 → 평소 상태로 복원 → process 를 뒤에서 실행
process: 두 줄 전사 → 시간순 합치기 → AI 에이전트로 회의록 작성 → output_dir 에 md 저장

전사와 회의록 작성은 몇 분에서 십몇 분이 걸려서 stop 과 분리해 뒤에서 돌린다.

[진행 상황을 알리는 세 가지 길]
- 효과음: 시작(Tink)·종료(Bottle)·실패(Basso). 권한이 필요 없어 항상 들린다.
- 메뉴 막대 앱: state/ 의 파일을 보고 아이콘을 바꾼다 (녹음 중 깜빡임, 작업 단계, 완성).
- 맥 알림: 보조 수단. "스크립트 편집기"의 알림 권한이 꺼져 있거나 집중 모드면 뜨지 않는다.
"""
from __future__ import annotations

import fcntl
import json
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import audio_state
import config
import menubar
import minutes
import recorder
import retention
import transcribe
import voices


def notify(message: str) -> None:
    print(message)
    script = 'display notification (item 1 of argv) with title "Meeting Recorder"'
    subprocess.run(["/usr/bin/osascript", "-e", f"on run argv\n{script}\nend run", message],
                   capture_output=True)


def play(sound: str) -> None:
    """효과음을 끝까지 낸 뒤 돌아온다. 녹음에 섞이지 않도록 녹음 시작 전·종료 후에만 부른다."""
    subprocess.run(["/usr/bin/afplay", sound], capture_output=True)


def start() -> int:
    if recorder.is_recording():
        notify("이미 녹음 중입니다.")
        return 1
    missing = config.missing_requirements()
    if missing:
        play(config.SOUND_ERROR)
        notify("시작할 수 없습니다. " + " ".join(missing))
        return 1
    config.RESULT_SEEN.touch()             # 지난 결과 표시는 새 녹음을 시작하면 "확인함"으로 넘긴다
    play(config.SOUND_START)               # 오디오를 바꾸기 전에 낸다. 뒤에 내면 '상대' 쪽에 녹음된다.
    try:
        meeting = audio_state.enter_meeting()
        recorder.start(meeting["input_name"])
    except (audio_state.AudioStateError, recorder.RecorderError) as error:
        # 중간에 실패하면 오디오가 회의 상태로 남지 않게 바로 되돌린다.
        if config.MEETING_STATE.exists():
            audio_state.restore_normal()
        play(config.SOUND_ERROR)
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
    # 작성 중 표시를 여기서 먼저 만든다. process 가 뜨기까지의 틈에 메뉴 막대 표시가 깜빡 사라지지 않게 한다.
    _progress(0, "준비 중")
    play(config.SOUND_STOP)
    notify("녹음 종료. 전사와 회의록 작성을 시작합니다." + (" " + " ".join(problems) if problems else ""))

    with open(session["base"] + ".process.log", "w") as log_file:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "process",
                          session["base"], session["started_at"]],
                         stdout=log_file, stderr=log_file, start_new_session=True)
    return 0


def _speaker_legend() -> str:
    """회의록 머리말에 넣는 화자 표시 설명. 읽는 사람이 이름을 얼마나 믿어도 되는지 알 수 있게 한다."""
    mine = f"**{config.MY_NAME}** = 내 마이크"
    if not config.SPEAKERS:
        return f"{mine}, **{config.OTHERS_NAME}** = 나머지 참석자 전원(구분 안 됨)"
    names = ", ".join(f"**{name}**" for name in config.SPEAKERS)
    return (f"{mine}, {names} = 목소리 견본과 비교한 자동 추정(틀릴 수 있음), "
            f"**{config.OTHERS_NAME}** = 누구인지 판단하지 못한 발언")


def _finish(ok: bool, message: str, path: Path | None = None) -> None:
    """작성 중 표시를 지우고 결과를 남긴다. 메뉴 막대 표시가 이 파일을 읽는다."""
    config.STATE_DIR.mkdir(exist_ok=True)
    config.RESULT.write_text(json.dumps(
        {"ok": ok, "message": message, "path": str(path) if path else None}, ensure_ascii=False))
    config.RESULT_SEEN.unlink(missing_ok=True)  # 새 결과이므로 "확인함" 표시를 지운다
    config.PROCESSING.unlink(missing_ok=True)
    notify(message)


# 작업 단계 수: 내 목소리 전사, 상대 목소리 전사, 회의록 작성
PROCESS_STEPS = 3


def _progress(index: int, step: str) -> None:
    """지금 몇 번째 단계인지 남긴다. 메뉴 막대 앱이 "작업 중 (2/3): …"으로 보여 준다."""
    config.STATE_DIR.mkdir(exist_ok=True)
    config.PROCESSING.write_text(json.dumps(
        {"index": index, "total": PROCESS_STEPS, "step": step}, ensure_ascii=False))


def process(base: Path, started_at: datetime) -> int:
    _progress(0, "준비 중")
    step = iter(range(1, PROCESS_STEPS))
    try:
        utterances, warnings = transcribe.transcribe(
            base, on_step=lambda speaker: _progress(next(step), f"{speaker} 목소리 전사"))
    except Exception as error:  # 전사 단계의 어떤 실패든 사용자에게 알리고 끝낸다 (녹음 원본은 남아 있다)
        _finish(False, f"전사 실패: {error}. 녹음 파일은 남아 있습니다: {base.name}")
        return 1
    transcript = transcribe.to_markdown(utterances)

    if utterances:
        _progress(PROCESS_STEPS, f"회의록 작성 ({config.MINUTES_COMMAND[0]})")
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
        "- 화자 표시: " + _speaker_legend(),
        f"- 녹음 원본: `{base}.me.flac`, `{base}.others.flac`",
    ]
    if warnings:
        header += ["", "> ⚠️ " + " / ".join(warnings)]
    document = "\n".join(header) + "\n\n" + body + "\n\n---\n\n## 전사 원문\n\n" + (transcript or "(없음)") + "\n"

    output = config.OUTPUT_DIR / f"회의록_{started_at:%Y-%m-%d_%H%M}.md"
    output.write_text(document)
    retention.delete_old_recordings()  # 회의록을 무사히 저장한 뒤에만 오래된 녹음을 정리한다
    if warnings:
        _finish(False, "회의록을 만들었지만 확인할 점이 있습니다: " + " / ".join(warnings), output)
    else:
        _finish(True, f"회의록 완성: {output}", output)
    return 0


def status() -> int:
    for problem in config.missing_requirements():
        print("준비 안 됨:", problem)
    print("녹음 중" if recorder.is_recording() else "녹음 중 아님")
    print("현재 오디오:", audio_state.current())
    for label, path in (("평소 상태", config.NORMAL_STATE), ("회의 상태", config.MEETING_STATE)):
        print(f"{label}:", path.read_text().replace("\n", " ") if path.exists() else "(저장된 것 없음)")
    print(menubar.status())
    return 0


def menubar_command(action) -> int:
    try:
        print(action())
    except menubar.MenubarError as error:
        print(error)
        return 1
    return 0


def voice_command(arguments: list[str]) -> int:
    action = arguments[0] if arguments else "list"
    try:
        if action == "setup":
            print(voices.setup())
        elif action == "add" and len(arguments) >= 3:
            print(voices.add(arguments[1], arguments[2], arguments[3:]))
        elif action == "remove" and len(arguments) == 2:
            print(voices.remove(arguments[1]))
        elif action == "list":
            print(voices.listing())
        else:
            print(voices.__doc__)
            return 2
    except voices.VoiceError as error:
        print(error)
        return 1
    return 0


def info() -> int:
    """메뉴 막대 앱이 메뉴에 보여 줄 값. 항목 이름은 menubar/AppInfo.swift 와 짝이다."""
    print(json.dumps({
        "my_name": config.MY_NAME,
        "mic_name": config.MIC_NAME,
        "loopback_name": config.LOOPBACK_NAME,
        "hotkey": config.HOTKEY,
        "minutes_command": shlex.join(config.MINUTES_COMMAND),
        "output_dir": str(config.OUTPUT_DIR),
        "recordings_dir": str(config.RECORDINGS_DIR),
        "keep_recordings_days": config.KEEP_RECORDINGS_DAYS,
        "speakers": list(config.SPEAKERS),
        "config_path": str(config.USER_CONFIG),
        "missing": config.missing_requirements(),
    }, ensure_ascii=False))
    return 0


def exclusive(action) -> int:
    """시작·종료를 한 번에 하나만 돌린다.

    시작에는 몇 초가 걸린다(효과음, 오디오 전환, 녹음기 기동). 그 사이에 단축키가 또 눌리면
    두 번째 실행이 "이미 회의 상태"로 실패하면서 첫 번째가 만든 오디오 설정을 되돌려 버린다.
    그래서 먼저 온 것이 끝날 때까지 뒤에 온 것은 아무것도 하지 않고 물러난다.
    """
    config.STATE_DIR.mkdir(exist_ok=True)
    with open(config.LOCK, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("앞선 시작/종료가 아직 처리 중입니다.")
            return 1
        return action()


def restore() -> int:
    problems = audio_state.restore_normal()
    notify("오디오 설정을 평소 상태로 되돌렸습니다." + (" " + " ".join(problems) if problems else ""))
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "toggle"
    if command == "toggle":
        return exclusive(lambda: stop() if config.SESSION.exists() else start())
    if command == "start":
        return exclusive(start)
    if command == "stop":
        return exclusive(stop)
    if command == "status":
        return status()
    if command == "restore":
        return restore()
    if command == "install":
        return menubar_command(menubar.install)
    if command == "uninstall":
        return menubar_command(menubar.uninstall)
    if command == "press":
        return menubar_command(menubar.press)
    if command == "info":
        return info()
    if command == "voice":
        return voice_command(argv[2:])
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
