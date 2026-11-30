"""sox 로 회의를 두 파일에 나눠 녹음한다.

<시작시각>.me.flac     = 내 마이크
<시작시각>.others.flac = 가상 장치(컴퓨터에서 나오는 상대 목소리)

두 줄을 따로 두는 이유: 전사할 때 "누가 말했는지"를 목소리 분석 없이 파일만으로 알 수 있다.

[왜 ffmpeg 가 아니라 sox 인가]
macOS 15 / ffmpeg 7 에서 ffmpeg 의 오디오 입력(avfoundation)은 종료 신호(SIGINT/SIGTERM)를 받아도 멈추지 않고
계속 녹음했고, 강제 종료하면 파일이 덜 닫혔다. sox 는 신호를 받는 즉시 파일을 닫고 끝난다.
ffmpeg 는 장치 입력이 아닌 파일 변환(transcribe.py)에만 쓴다.

두 녹음은 수 밀리초 간격으로 따로 시작한다. 문장 단위 시각에는 영향이 없다.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path

import config

# sox 의 기본 버퍼(8192바이트)로는 16채널 장치를 받을 때 "buffer overrun. Data discarded" 가 나며
# 소리 일부가 버려진다(25초에 약 20회 실측). 이 크기로 키우면 0회가 된다.
SOX_BUFFER_BYTES = 131072

TRACK_ME = "me"
TRACK_OTHERS = "others"


class RecorderError(RuntimeError):
    pass


def track_path(base: Path, track: str) -> Path:
    return base.parent / f"{base.name}.{track}.flac"


def is_recording() -> bool:
    if not config.SESSION.exists():
        return False
    return any(_alive(pid) for pid in json.loads(config.SESSION.read_text())["pids"])


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _record(device: str, output: Path, remix: str) -> subprocess.Popen:
    log = open(output.with_suffix(".log"), "w")
    # start_new_session: 단축키 도구가 끝나도 녹음은 계속 돌게 한다.
    return subprocess.Popen(
        [config.SOX, "-q", "--buffer", str(SOX_BUFFER_BYTES),
         "-t", "coreaudio", device, "-b", "16", str(output), "remix", remix],
        stdout=log, stderr=log, start_new_session=True)


def start(mic_name: str) -> Path:
    """녹음을 시작하고 파일 이름의 공통 앞부분(base)을 돌려준다."""
    config.RECORDINGS_DIR.mkdir(exist_ok=True)
    started = datetime.now()
    base = config.RECORDINGS_DIR / f"{started:%Y-%m-%d_%H%M%S}"

    processes = [
        # remix - : 마이크의 모든 채널을 한 줄로 합친다.
        _record(mic_name, track_path(base, TRACK_ME), "-"),
        # 가상 장치가 16채널이어도 통화 앱은 앞의 2채널(좌·우)만 쓴다. 16개를 다 합치면 소리가 1/8 로 작아진다.
        _record(config.LOOPBACK_NAME, track_path(base, TRACK_OTHERS), "1,2"),
    ]
    time.sleep(1.5)
    if any(p.poll() is not None for p in processes):
        for p in processes:
            if p.poll() is None:
                p.terminate()
        raise RecorderError(f"녹음을 시작하지 못했습니다. 로그: {base}.*.log")

    config.SESSION.write_text(json.dumps(
        {"pids": [p.pid for p in processes], "base": str(base),
         "started_at": started.isoformat(timespec="seconds")},
        ensure_ascii=False, indent=2))
    return base


def stop() -> dict:
    """녹음을 끝내고 세션 정보(base, started_at)를 돌려준다."""
    session = json.loads(config.SESSION.read_text())
    for pid in session["pids"]:
        if _alive(pid):
            os.kill(pid, signal.SIGTERM)
    deadline = time.time() + 10
    while time.time() < deadline and any(_alive(pid) for pid in session["pids"]):
        time.sleep(0.1)
    for pid in session["pids"]:
        if _alive(pid):
            os.kill(pid, signal.SIGKILL)
    config.SESSION.unlink()
    return session
