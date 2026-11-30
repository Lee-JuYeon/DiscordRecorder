"""회의용 오디오 설정으로 바꾸고, 끝나면 평소 설정으로 되돌린다.

[왜 두 상태를 저장하나]
- normal.json  : 회의 직전의 기본 입력·출력. 끝나면 이대로 되돌린다.
- meeting.json : 회의 중 기본 입력·출력. 녹음이 어떤 장치로 돌았는지 나중에 확인하는 용도이고,
                 되돌릴 때 지워야 할 다중 출력 기기의 UID 도 여기에 있다.
파일로 남겨 두기 때문에 녹음 도중 맥이 꺼지거나 스크립트가 죽어도 `meeting restore` 로 복구할 수 있다.

[회의 상태가 하는 일]
- 출력 = "지금 듣던 장치 + BlackHole" 다중 출력 기기 → 나는 그대로 듣고, 같은 소리가 녹음 쪽으로도 간다.
- 입력 = 설정에 적은 마이크(mic_name). 블루투스 헤드셋으로 듣는 경우, 헤드셋 마이크가 켜지면 듣는 소리 음질이
  크게 떨어지므로 별도 마이크를 적어 두는 것이 좋다. 비워 두면 입력은 바꾸지 않는다.

통화 앱(디스코드 등)의 음성 설정에서 입력·출력 장치가 "Default(기본값)"여야 이 변경을 따라온다.
"""
from __future__ import annotations

import json
import subprocess

import config


class AudioStateError(RuntimeError):
    pass


def _audioctl(*args: str) -> str:
    result = subprocess.run([str(config.AUDIOCTL), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise AudioStateError(result.stderr.strip() or f"audioctl {' '.join(args)} 실패")
    return result.stdout.strip()


def current() -> dict:
    return json.loads(_audioctl("get"))


def devices() -> list[dict]:
    rows = []
    for line in _audioctl("list").splitlines():
        uid, inputs, outputs, name = line.split("\t", 3)
        rows.append({"uid": uid, "inputs": int(inputs), "outputs": int(outputs), "name": name})
    return rows


def _find_input(name: str) -> dict | None:
    return next((d for d in devices() if d["name"] == name and d["inputs"] > 0), None)


def _find_output(name: str) -> dict | None:
    return next((d for d in devices() if d["name"] == name and d["outputs"] > 0), None)


def _exists(uid: str) -> bool:
    return any(d["uid"] == uid for d in devices())


def enter_meeting() -> dict:
    """평소 상태를 저장하고 회의 상태로 바꾼다. 회의 상태(dict)를 돌려준다."""
    normal = current()
    loopback = _find_output(config.LOOPBACK_NAME)
    if not loopback:
        raise AudioStateError(f"{config.LOOPBACK_NAME} 장치가 없습니다. config.json 의 loopback_name 을 확인하세요.")
    if normal["output_uid"].startswith(config.MULTI_OUTPUT_UID_PREFIX) or normal["output_uid"] == loopback["uid"]:
        # 지난 녹음이 비정상 종료돼 회의 상태가 남아 있는 경우. 이걸 "평소 상태"로 저장하면 원래 설정을 잃는다.
        raise AudioStateError("오디오가 이미 회의 상태입니다. 먼저 `meeting restore` 를 실행하세요.")

    config.STATE_DIR.mkdir(exist_ok=True)
    config.NORMAL_STATE.write_text(json.dumps(normal, ensure_ascii=False, indent=2))

    multi_uid = _audioctl("create-multi", config.MULTI_OUTPUT_NAME, normal["output_uid"], loopback["uid"])
    meeting = {
        "multi_uid": multi_uid,
        "output_uid": multi_uid,
        "output_name": config.MULTI_OUTPUT_NAME,
        "listen_uid": normal["output_uid"],
        "listen_name": normal["output_name"],
        "input_uid": normal["input_uid"],
        "input_name": normal["input_name"],
    }
    # 다중 출력 기기를 만든 직후에 바로 기록한다. 아래 단계에서 실패해도 restore 가 이 기기를 지울 수 있다.
    config.MEETING_STATE.write_text(json.dumps(meeting, ensure_ascii=False, indent=2))

    _audioctl("set-output", multi_uid)
    mic = _find_input(config.MIC_NAME) if config.MIC_NAME else None
    if config.MIC_NAME and not mic:
        # 마이크가 뽑혀 있는 경우. 녹음을 막지 않고 그때의 기본 입력으로 진행한다.
        meeting["mic_fallback"] = f"설정한 마이크({config.MIC_NAME})가 없어 {normal['input_name']}(으)로 녹음합니다."
    if mic:
        _audioctl("set-input", mic["uid"])
        meeting["input_uid"], meeting["input_name"] = mic["uid"], mic["name"]
    config.MEETING_STATE.write_text(json.dumps(meeting, ensure_ascii=False, indent=2))
    return meeting


def restore_normal() -> list[str]:
    """평소 상태로 되돌리고 다중 출력 기기를 지운다. 되돌리지 못한 항목을 문장 목록으로 돌려준다."""
    problems: list[str] = []
    if config.NORMAL_STATE.exists():
        normal = json.loads(config.NORMAL_STATE.read_text())
        for kind, label in (("output", "출력"), ("input", "입력")):
            uid, name = normal[f"{kind}_uid"], normal[f"{kind}_name"]
            if not _exists(uid):
                # 회의 중에 헤드셋을 끄거나 뽑은 경우. 맥이 고른 기본값을 그대로 둔다.
                problems.append(f"평소 {label} 장치({name})가 연결돼 있지 않아 되돌리지 못했습니다.")
                continue
            try:
                _audioctl(f"set-{kind}", uid)
            except AudioStateError as error:
                problems.append(f"{label} 복원 실패: {error}")
    else:
        problems.append("저장된 평소 상태가 없습니다.")

    if config.MEETING_STATE.exists():
        meeting = json.loads(config.MEETING_STATE.read_text())
        try:
            _audioctl("destroy", meeting["multi_uid"])
            config.MEETING_STATE.rename(config.STATE_DIR / "meeting.last.json")  # 기록은 남기되 "회의 중 아님"으로
        except AudioStateError as error:
            problems.append(f"다중 출력 기기 삭제 실패: {error}")
    return problems
