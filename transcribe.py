"""두 녹음 파일(나 / 상대)을 각각 글로 옮기고, 시간 순서대로 하나로 합친다.

흐름: flac → 16kHz wav → whisper.cpp → 문장별 시작 시각 → 두 줄을 시간순으로 섞기
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import config
import recorder
import speakers


def _to_wav(audio: Path, wav: Path) -> None:
    # whisper.cpp 는 16kHz 한 채널 wav 만 받는다.
    subprocess.run(
        [config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
         "-i", str(audio), "-ar", "16000", "-ac", "1", str(wav)],
        check=True)


def peak_db(wav: Path) -> float:
    """그 줄에서 가장 큰 소리의 크기(dB). 장치 연결이 잘못돼 무음으로 녹음된 경우를 잡아내는 데 쓴다."""
    result = subprocess.run(
        [config.FFMPEG, "-hide_banner", "-nostdin", "-i", str(wav), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True)
    match = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", result.stderr)
    if not match or match.group(1) == "-inf":
        return float("-inf")
    return float(match.group(1))


def _whisper(wav: Path) -> list[dict]:
    out_base = wav.with_suffix("")
    subprocess.run(
        [config.WHISPER, "-m", str(config.WHISPER_MODEL), "-l", config.LANGUAGE,
         "--vad", "-vm", str(config.VAD_MODEL),
         "-oj", "-of", str(out_base), "-np", "-f", str(wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    data = json.loads(out_base.with_suffix(".json").read_text())
    segments = []
    for item in data["transcription"]:
        text = item["text"].strip()
        if text:
            segments.append({"start_ms": item["offsets"]["from"], "end_ms": item["offsets"]["to"], "text": text})
    return segments


def transcribe(base: Path, on_step=lambda speaker: None) -> tuple[list[dict], list[str]]:
    """(발언 목록, 경고 목록)을 돌려준다. 발언 = {speaker, start_ms, end_ms, text}.

    base 는 녹음 파일 이름의 공통 앞부분이다 (recorder.track_path 참고).
    on_step 은 한 사람 몫의 전사를 시작할 때마다 그 이름으로 불린다 (진행 상황 표시용).
    """
    work = base.parent / f"{base.name}.work"  # 전사 결과(json)를 두는 곳. 전사용 wav 는 쓰고 바로 지운다
    work.mkdir(exist_ok=True)
    tracks = ((recorder.TRACK_ME, config.MY_NAME), (recorder.TRACK_OTHERS, config.OTHERS_NAME))

    utterances: list[dict] = []
    warnings: list[str] = []
    for track, speaker in tracks:
        on_step(speaker)
        audio = recorder.track_path(base, track)
        if not audio.exists():
            warnings.append(f"'{speaker}' 쪽 녹음 파일이 없습니다.")
            continue
        wav = work / f"{track}.wav"
        _to_wav(audio, wav)
        try:
            if peak_db(wav) < config.SILENT_TRACK_DB:
                warnings.append(f"'{speaker}' 쪽 소리가 거의 녹음되지 않았습니다. 장치 연결을 확인하세요.")
                continue
            segments = _whisper(wav)
            names = [speaker] * len(segments)
            if track == recorder.TRACK_OTHERS and config.SPEAKERS and segments:
                names, trouble = _name_others(wav, segments)
                if trouble:
                    warnings.append(trouble)
            for name, segment in zip(names, segments):
                utterances.append({"speaker": name, **segment})
        finally:
            # 전사용 wav 는 원본 flac 보다 크고, 원본에서 언제든 다시 만들 수 있으므로 바로 지운다.
            # 전사 결과(json)는 작아서 남겨 둔다.
            wav.unlink(missing_ok=True)

    utterances.sort(key=lambda u: u["start_ms"])
    return _join_same_speaker(utterances), warnings


def _name_others(wav: Path, segments: list[dict]) -> tuple[list[str], str | None]:
    """'상대' 쪽 조각마다 등록된 사람 이름을 붙인다. 판단하지 못한 조각은 others_name 으로 둔다.

    목소리 구분은 선택 기능이므로, 준비가 안 됐거나 실패해도 전사를 멈추지 않고 경고만 남긴다.
    """
    fallback = [config.OTHERS_NAME] * len(segments)
    trouble = speakers.problem()
    if trouble:
        return fallback, trouble
    try:
        labels = speakers.label_segments(wav, segments)
    except Exception as error:  # 견본 파일이 없거나 깨진 경우 등
        return fallback, f"목소리 구분에 실패해 전부 '{config.OTHERS_NAME}'(으)로 표시했습니다: {error}"
    return [label or config.OTHERS_NAME for label in labels], None


def _join_same_speaker(utterances: list[dict], max_gap_ms: int = 2000, max_length_ms: int = 30000) -> list[dict]:
    """같은 사람이 끊지 않고 이어 말한 문장들을 한 덩어리로 묶는다. 읽기 쉽게 하려는 것뿐이다.

    한 덩어리는 max_length_ms 를 넘기지 않는다. 길게 혼자 말할 때도 시각 표시가 30초마다는 남아야
    회의록의 근거 시각으로 원문을 찾아갈 수 있다.
    """
    joined: list[dict] = []
    for u in utterances:
        last = joined[-1] if joined else None
        if (last and last["speaker"] == u["speaker"]
                and u["start_ms"] - last["end_ms"] <= max_gap_ms
                and u["end_ms"] - last["start_ms"] <= max_length_ms):
            last["text"] += " " + u["text"]
            last["end_ms"] = u["end_ms"]
        else:
            joined.append(dict(u))
    return joined


def to_markdown(utterances: list[dict]) -> str:
    lines = []
    for u in utterances:
        seconds = u["start_ms"] // 1000
        stamp = f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
        lines.append(f"- [{stamp}] **{u['speaker']}**: {u['text']}")
    return "\n".join(lines)
