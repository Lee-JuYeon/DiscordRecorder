"""'상대' 쪽 발언에 사람 이름을 붙인다 (선택 기능).

'상대' 녹음에는 여러 사람이 한 줄로 섞여 있다. 각 사람의 목소리 견본을 미리 등록해 두면,
발언마다 "목소리 지문"(목소리 특징을 숫자 묶음으로 뽑은 것)을 견본과 비교해 가장 가까운 사람의 이름을 붙인다.

[왜 견본 등록 방식인가]
견본 없이 "비슷한 목소리끼리 묶기"만 하면 기준값에 따라 한 사람으로 뭉치거나 여러 명으로 쪼개졌다.
견본과 비교하는 방식은 남·여 2인 대화 실측에서 45개 중 44개가 맞았다(2초 미만 발언 24개 중 23개).

[한계 — 회의록에도 "자동 추정"이라고 적는다]
- 두 사람이 동시에 말한 구간은 한 사람으로 붙는다.
- "네", "음" 같은 아주 짧은 말은 판단하지 않고 바로 앞 발언의 사람을 따른다.
- 등록하지 않은 사람의 말은 누구와도 충분히 닮지 않으면 '상대'로 남는다.

[준비물]
sherpa-onnx 와 numpy, 그리고 목소리 지문 모델 파일. `meeting voice setup` 이 설치한다.
이 기능을 쓰지 않으면(등록된 목소리가 없으면) 아무것도 필요 없고 이 파일의 무거운 부분은 불리지 않는다.
"""
from __future__ import annotations

import wave
from pathlib import Path

import config

MODEL = Path.home() / ".cache" / "discord-recorder" / "speaker-eres2net-base.onnx"
MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx")
SAMPLE_RATE = 16000

# 이보다 짧은 발언은 목소리 지문이 불안정해서 판단하지 않는다.
MIN_SECONDS = 0.6
# 가장 가까운 견본과의 유사도가 이보다 낮으면 "등록된 사람이 아니다"로 본다.
# 실측: 등록된 사람의 발언은 하위 10% 가 0.51, 등록 안 된 사람의 발언은 최대 0.43 이었다.
MIN_SIMILARITY = 0.45
# 판단을 건너뛴 짧은 발언이 앞 발언의 사람을 물려받을 수 있는 최대 간격.
INHERIT_GAP_MS = 1000


class SpeakerError(RuntimeError):
    pass


def problem() -> str | None:
    """이 기능을 쓸 수 없는 이유를 문장으로 돌려준다. 쓸 수 있으면 None."""
    try:
        import numpy  # noqa: F401
        import sherpa_onnx  # noqa: F401
    except ImportError:
        return "목소리 구분에 필요한 라이브러리가 없습니다. ./meeting voice setup 을 실행하세요."
    if not MODEL.exists():
        return "목소리 지문 모델이 없습니다. ./meeting voice setup 을 실행하세요."
    return None


def _read_wav(path: Path):
    import numpy as np
    with wave.open(str(path)) as file:
        if file.getframerate() != SAMPLE_RATE or file.getnchannels() != 1 or file.getsampwidth() != 2:
            raise SpeakerError(f"16kHz 한 채널 16비트 wav 가 아닙니다: {path}")
        raw = file.readframes(file.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


class Identifier:
    """등록된 견본들의 목소리 지문을 들고 있다가, 발언 조각이 누구 것인지 답한다."""

    def __init__(self, voices: dict[str, Path]):
        import sherpa_onnx
        self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODEL), num_threads=2))
        self._enrolled = {name: self._embed(_read_wav(path)) for name, path in voices.items()}

    def _embed(self, samples):
        import numpy as np
        stream = self._extractor.create_stream()
        stream.accept_waveform(SAMPLE_RATE, samples)
        stream.input_finished()
        vector = np.array(self._extractor.compute(stream))
        return vector / np.linalg.norm(vector)  # 길이를 1로 맞춰 두면 내적이 곧 유사도(-1~1)다

    def identify(self, samples) -> str | None:
        """가장 닮은 등록자의 이름. 충분히 닮은 사람이 없으면 None."""
        vector = self._embed(samples)
        name, similarity = max(((n, float(vector @ e)) for n, e in self._enrolled.items()), key=lambda p: p[1])
        return name if similarity >= MIN_SIMILARITY else None


def label_segments(wav: Path, segments: list[dict]) -> list[str | None]:
    """segments(전사 조각, 시간순)마다 사람 이름 또는 None 을 돌려준다. 순서와 개수는 segments 와 같다."""
    identifier = Identifier(config.SPEAKERS)
    audio = _read_wav(wav)
    labels: list[str | None] = []
    for index, segment in enumerate(segments):
        start, end = segment["start_ms"], segment["end_ms"]
        if (end - start) / 1000 >= MIN_SECONDS:
            labels.append(identifier.identify(audio[start * SAMPLE_RATE // 1000:end * SAMPLE_RATE // 1000]))
            continue
        # 너무 짧은 말: 바로 앞 발언에 이어진 것이면 그 사람의 말로 본다.
        previous = segments[index - 1] if index else None
        if previous and start - previous["end_ms"] <= INHERIT_GAP_MS:
            labels.append(labels[-1])
        else:
            labels.append(None)
    return labels
