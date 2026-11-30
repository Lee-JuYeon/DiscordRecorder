"""설정값 모음.

기본값은 이 파일에 있고, 사람마다 다른 값(이름, 마이크, 모델 등)은 같은 폴더의 `config.json` 에 적는다.
`config.json` 은 깃에 올리지 않는다. 처음에는 `config.example.json` 을 복사해서 만든다.
다른 파일은 여기 있는 값을 읽기만 한다.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
USER_CONFIG = ROOT / "config.json"

# 회의록만 쓰게 하려고 Claude Code 의 기본 시스템 프롬프트를 바꾸고 도구를 전부 끈다.
# (기본값이면 코딩 도우미로 동작해서 파일을 뒤지거나 설명을 덧붙인다.)
#   --tools ""                  파일·명령 도구를 전부 끈다
#   --strict-mcp-config         연결된 외부 도구(MCP)도 불러오지 않는다
#   --no-session-persistence    회의 내용을 대화 기록으로 남기지 않는다
_DEFAULT_MINUTES_COMMAND = (
    'claude -p --tools "" --strict-mcp-config --no-session-persistence '
    '--system-prompt "You write meeting minutes. Output only the requested markdown. Do not use tools."'
)

_DEFAULTS = {
    # 회의록에 표시할 이름. 녹음은 두 줄뿐이다: 내 마이크 / 컴퓨터에서 나오는 나머지 사람들.
    # 나머지 사람들은 한 줄에 섞여 있어서 누가 누구인지 기계가 구분하지 못한다.
    "my_name": "나",
    "others_name": "상대",
    # 내 목소리를 녹음할 마이크 이름("오디오 MIDI 설정" 앱에 보이는 그대로).
    # 비워 두면 녹음을 시작하는 순간의 기본 입력 장치를 쓴다.
    "mic_name": "",
    # 컴퓨터 소리를 녹음 쪽으로 돌려주는 가상 장치 이름. BlackHole 2ch / 16ch 모두 된다.
    "loopback_name": "BlackHole 2ch",
    # 전사 언어 (whisper 언어 코드)
    "language": "ko",
    # whisper.cpp 모델 파일과 말소리 구간 감지(VAD) 모델 파일. setup.sh 가 이 위치에 내려받는다.
    "whisper_model": "~/.cache/whisper-cpp/ggml-large-v3-turbo.bin",
    "vad_model": "~/.cache/whisper-cpp/ggml-silero-v5.1.2.bin",
    # 회의록을 쓸 AI 에이전트 명령. 각자 자기 컴퓨터에 로그인돼 있는 에이전트를 부른다.
    # 조건은 하나다: 지시문을 표준 입력(stdin)으로 받고, 답을 표준 출력(stdout)으로 내는 명령일 것.
    # 기본값은 Claude Code 를 도구 없이 한 번 실행하는 명령이다.
    "minutes_command": _DEFAULT_MINUTES_COMMAND,
    # 완성된 회의록 md 를 둘 폴더
    "output_dir": "~/Desktop",
    # '상대' 쪽 발언에 이름을 붙이기 위한 목소리 견본. {"이름": "voices/이름.wav"}
    # 직접 고치지 말고 `meeting voice add` 로 등록한다. 비어 있으면 상대는 전부 others_name 으로 나온다.
    "speakers": {},
    # 녹음 원본을 며칠 동안 남겨 둘지. 이 날수가 지난 녹음은 다음 회의록을 만들 때 지운다. 0 이면 지우지 않는다.
    "keep_recordings_days": 30,
    # 녹음 시작/종료 전역 단축키. `meeting install` 로 등록한다.
    # 보조키: ctrl, opt, cmd, shift / 키: a-z, 0-9, f1-f19
    "hotkey": "ctrl+opt+cmd+r",
}


def _load() -> dict:
    values = dict(_DEFAULTS)
    if USER_CONFIG.exists():
        user = json.loads(USER_CONFIG.read_text())
        unknown = set(user) - set(_DEFAULTS)
        if unknown:
            raise SystemExit(f"config.json 에 모르는 항목이 있습니다: {', '.join(sorted(unknown))}")
        values.update(user)
    return values


def _find_tool(name: str) -> str | None:
    # 단축키로 실행하면 PATH 가 거의 비어 있어서 Homebrew 위치를 직접 더해 찾는다.
    search = os.pathsep.join([os.environ.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin",
                              str(Path.home() / ".local/bin")])
    return shutil.which(name, path=search)


_values = _load()

MY_NAME: str = _values["my_name"]
OTHERS_NAME: str = _values["others_name"]
MIC_NAME: str = _values["mic_name"]
LOOPBACK_NAME: str = _values["loopback_name"]
LANGUAGE: str = _values["language"]
WHISPER_MODEL = Path(_values["whisper_model"]).expanduser()
# VAD: 말소리가 있는 구간만 골라낸다. 이게 없으면 조용한 구간에서 전사기가 없는 말을 지어낸다.
# (내 마이크 줄은 상대가 말하는 동안 계속 조용하므로 꼭 필요하다.)
VAD_MODEL = Path(_values["vad_model"]).expanduser()
MINUTES_COMMAND: list[str] = shlex.split(_values["minutes_command"])
OUTPUT_DIR = Path(_values["output_dir"]).expanduser()
HOTKEY: str = _values["hotkey"]
KEEP_RECORDINGS_DAYS: int = int(_values["keep_recordings_days"])
# 견본 경로는 이 폴더 기준 상대 경로로 적혀 있을 수 있다.
SPEAKERS: dict[str, Path] = {
    name: (ROOT / Path(path).expanduser()) for name, path in _values["speakers"].items()
}

# ── 실행 파일 ─────────────────────────────────────────────────────────
AUDIOCTL = ROOT / "bin" / "audioctl"   # audioctl.swift 를 빌드한 것 (setup.sh)
SOX = _find_tool("sox")                # 녹음용
FFMPEG = _find_tool("ffmpeg")          # 파일 변환·음량 측정용 (녹음에는 쓰지 않는다. recorder.py 참고)
WHISPER = _find_tool("whisper-cli")    # 전사용 (whisper.cpp)
# 회의록 작성 에이전트. 명령의 첫 낱말(실행 파일)만 실제 위치로 바꿔 둔다. 못 찾으면 None.
MINUTES_TOOL = _find_tool(MINUTES_COMMAND[0]) if MINUTES_COMMAND else None

# ── 고정값 ────────────────────────────────────────────────────────────
MULTI_OUTPUT_NAME = "Meeting Recorder Output"        # 회의 동안만 만들어 쓰는 "듣는 장치 + 가상 장치" 묶음
MULTI_OUTPUT_UID_PREFIX = "meeting-recorder-multi-"  # audioctl.swift 가 붙이는 UID 앞부분
MINUTES_TIMEOUT_SEC = 30 * 60
MINUTES_PROMPT = ROOT / "minutes_prompt.md"
SILENT_TRACK_DB = -55.0  # 이 값보다 조용하면 그 줄은 사실상 무음으로 보고 경고한다 (dB, 0 이 가장 큼)

# ── 저장 위치 ─────────────────────────────────────────────────────────
STATE_DIR = ROOT / "state"            # 평소/회의 오디오 설정과 진행 중인 녹음 정보
RECORDINGS_DIR = ROOT / "recordings"  # 녹음 원본과 중간 파일
NORMAL_STATE = STATE_DIR / "normal.json"    # 회의 전(평소) 기본 입력·출력
MEETING_STATE = STATE_DIR / "meeting.json"  # 회의 중 기본 입력·출력
SESSION = STATE_DIR / "session.json"        # 이 파일이 있으면 "녹음 중"
PROCESSING = STATE_DIR / "processing.json"  # 이 파일이 있으면 "전사·회의록 작성 중"
RESULT = STATE_DIR / "result.json"          # 마지막 작성 결과 (성공 여부, 안내문, 회의록 경로)
RESULT_SEEN = STATE_DIR / "result.seen"     # 메뉴 막대 앱이 "결과를 확인했다"고 남기는 표시
LOCK = STATE_DIR / "lock"                   # 시작·종료가 동시에 두 번 돌지 않게 잡는 잠금 파일
# 위 상태 파일들은 메뉴 막대 앱(menubar/MeetingPhase.swift)이 상태를 아는 유일한 통로다. 이름을 바꾸면 그쪽도 바꾼다.

# 시작·종료를 귀로 알 수 있게 내는 맥 기본 효과음. 맥 알림은 권한·집중 모드에 따라 안 뜰 수 있어서 소리를 함께 쓴다.
SOUND_START = "/System/Library/Sounds/Tink.aiff"   # 짧은 소리여야 한다. 이 소리가 끝난 뒤에 녹음이 시작된다.
SOUND_STOP = "/System/Library/Sounds/Bottle.aiff"
SOUND_ERROR = "/System/Library/Sounds/Basso.aiff"


def missing_requirements() -> list[str]:
    """빠진 준비물을 문장 목록으로 돌려준다. 비어 있으면 실행할 수 있다."""
    problems = []
    for label, tool in (("sox", SOX), ("ffmpeg", FFMPEG), ("whisper-cli (whisper.cpp)", WHISPER)):
        if not tool:
            problems.append(f"{label} 를 찾지 못했습니다.")
    if not MINUTES_TOOL:
        name = MINUTES_COMMAND[0] if MINUTES_COMMAND else "(비어 있음)"
        problems.append(f"회의록 작성 에이전트 명령을 찾지 못했습니다: {name} (config.json 의 minutes_command)")
    if not AUDIOCTL.exists():
        problems.append("bin/audioctl 이 없습니다. ./setup.sh 를 실행하세요.")
    for label, path in (("전사 모델", WHISPER_MODEL), ("VAD 모델", VAD_MODEL)):
        if not path.exists():
            problems.append(f"{label} 파일이 없습니다: {path} (./setup.sh 가 내려받습니다)")
    return problems
