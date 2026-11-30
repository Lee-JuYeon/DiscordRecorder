"""목소리 견본을 등록·삭제하고, 목소리 구분에 필요한 것을 설치한다.

    meeting voice setup                         라이브러리와 모델 설치 (처음 한 번)
    meeting voice add <이름> <녹음 이름> <구간>...  녹음의 '상대' 쪽에서 구간을 잘라 견본으로 등록
    meeting voice list                          등록된 사람 보기
    meeting voice remove <이름>                  견본 삭제

[견본 고르는 법]
회의록 맨 아래 "전사 원문"의 시각을 보고, 그 사람이 혼자 또렷하게 말한 구간을 고른다.
합쳐서 10~30초면 충분하다. 구간은 "121.3-126.5"(초) 또는 "2:01-2:07"(분:초)로 적고 여러 개를 줄 수 있다.
    예) meeting voice add 민수 recordings/2026-12-03_200012 2:01-2:07 2:17-2:19

[보관]
견본은 voices/<이름>.wav 로 저장하고, config.json 의 speakers 에 이름과 경로를 적는다.
목소리는 개인 정보이므로 voices/ 는 깃에 올리지 않는다(.gitignore).
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

import config
import recorder
import speakers

VOICES_DIR = config.ROOT / "voices"
VENV = config.ROOT / ".venv"


class VoiceError(RuntimeError):
    pass


def setup() -> str:
    """이 폴더 안의 격리 환경(.venv)에 라이브러리를 설치하고 모델을 내려받는다. 맥의 파이썬은 건드리지 않는다."""
    if not VENV.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    result = subprocess.run([str(VENV / "bin" / "pip"), "install", "--quiet", "sherpa-onnx", "numpy"])
    if result.returncode != 0:
        raise VoiceError("라이브러리 설치에 실패했습니다.")
    if not speakers.MODEL.exists():
        speakers.MODEL.parent.mkdir(parents=True, exist_ok=True)
        part = speakers.MODEL.with_suffix(".part")
        urllib.request.urlretrieve(speakers.MODEL_URL, part)
        part.rename(speakers.MODEL)
    return "목소리 구분 준비 완료. 이제 ./meeting voice add 로 견본을 등록하세요."


def _seconds(text: str) -> float:
    """ "121.3" 또는 "2:01" 또는 "1:02:03" → 초 """
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def _parse_range(text: str) -> tuple[float, float]:
    try:
        start_text, end_text = text.split("-")
        start, end = _seconds(start_text), _seconds(end_text)
    except ValueError:
        raise VoiceError(f"구간을 읽지 못했습니다: {text} (예: 121.3-126.5 또는 2:01-2:07)") from None
    if end <= start:
        raise VoiceError(f"구간의 끝이 시작보다 앞입니다: {text}")
    return start, end


def _save_config(update) -> None:
    """config.json 의 speakers 항목만 고쳐서 다시 쓴다. 다른 항목은 그대로 둔다."""
    data = json.loads(config.USER_CONFIG.read_text()) if config.USER_CONFIG.exists() else {}
    registered = dict(data.get("speakers", {}))
    update(registered)
    data["speakers"] = registered
    config.USER_CONFIG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def add(name: str, recording: str, ranges: list[str]) -> str:
    if not ranges:
        raise VoiceError("구간을 하나 이상 적어야 합니다. (예: 2:01-2:07)")
    if name in (config.MY_NAME, config.OTHERS_NAME):
        raise VoiceError(f"'{name}' 은(는) 이미 쓰는 이름입니다. 다른 이름을 고르세요.")
    source = recorder.track_path(Path(recording).resolve(), recorder.TRACK_OTHERS)
    if not source.exists():
        raise VoiceError(f"녹음을 찾지 못했습니다: {source}")
    parsed = [_parse_range(text) for text in ranges]

    # 구간들을 차례로 잘라 하나로 이어 붙인다. 견본은 전사와 같은 형식(16kHz 한 채널)으로 둔다.
    trims = "".join(f"[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS[p{i}];" for i, (s, e) in enumerate(parsed))
    joined = "".join(f"[p{i}]" for i in range(len(parsed))) + f"concat=n={len(parsed)}:v=0:a=1[out]"
    VOICES_DIR.mkdir(exist_ok=True)
    output = VOICES_DIR / f"{name}.wav"
    result = subprocess.run(
        [config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(source),
         "-filter_complex", trims + joined, "-map", "[out]",
         "-ar", str(speakers.SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(output)],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise VoiceError("견본을 자르지 못했습니다: " + result.stderr.strip())

    total = sum(end - start for start, end in parsed)
    _save_config(lambda registered: registered.__setitem__(name, str(output.relative_to(config.ROOT))))
    note = " 10초보다 짧으면 정확도가 떨어질 수 있습니다." if total < 10 else ""
    return f"'{name}' 견본 등록: {total:.0f}초 ({output.name}).{note}"


def remove(name: str) -> str:
    if name not in config.SPEAKERS:
        raise VoiceError(f"등록되지 않은 이름입니다: {name}")
    config.SPEAKERS[name].unlink(missing_ok=True)
    _save_config(lambda registered: registered.pop(name, None))
    return f"'{name}' 견본을 지웠습니다."


def listing() -> str:
    lines = [f"- {name}: {path}" for name, path in config.SPEAKERS.items()] or ["등록된 목소리가 없습니다."]
    trouble = speakers.problem()
    if trouble:
        lines.append(trouble)
    return "\n".join(lines)
