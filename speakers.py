"""'상대' 쪽 발언에 사람 이름을 붙인다 (선택 기능).

'상대' 녹음에는 여러 사람이 한 줄로 섞여 있다. 각 사람의 목소리 견본을 미리 등록해 두면,
발언마다 "목소리 지문"(목소리 특징을 숫자 묶음으로 뽑은 것)을 견본과 비교해 가장 가까운 사람의 이름을 붙인다.

[판단 순서]
1. 목소리 지문: 발언이 충분히 길면 견본과 지문을 비교한다. 충분히 닮았으면 그 사람 이름을 붙인다.
2. 높낮이: 1번으로 못 가렸으면 발언의 목소리 높낮이가 누구의 평소 범위에 드는지 본다(pitch.py).
   한 사람의 범위에만 들면 그 이름에 "(추정)"을 달아 붙인다. 근거가 약한 쪽이라 표시를 따로 한다.
   단, 지문이 (기준에는 못 미쳤어도) 다른 사람을 더 닮았다고 하면 두 근거가 어긋난 것이므로 붙이지 않는다.
3. 물려받기: 그래도 못 가린 아주 짧은 말은 바로 앞 발언에 이어진 것이면 그 사람을 따른다.
4. 나머지는 None (부르는 쪽이 '상대'로 적는다).

[왜 높낮이를 더했는가]
지문만 쓰던 때, 99분 3인 회의에서 상대 쪽 479개 발언 중 132개가 '상대'로 남았다. 대부분 "네", "알겠습니다" 같은
짧은 맞장구였다. 지문은 1초쯤 말해야 안정적인데 높낮이는 0.1초로도 잴 수 있다.
사람마다의 범위는 등록된 견본에서 직접 재므로 "남자/여자" 같은 고정된 숫자는 없다.
두 사람의 범위가 겹치면 겹치는 높낮이에서는 판단하지 않는다(목소리 높이가 비슷한 사람들끼리는 이 단계가 힘을 못 쓴다).
실측(같은 회의, 지문이 확실한 발언을 0.4초씩 자른 3,783조각): 높낮이만으로 붙인 이름의 약 95% 가 맞았다.
틀린 것은 거의 다 낮은 목소리의 사람이 말끝을 올리거나 힘줘 말해 높은 사람의 범위로 들어간 경우다.

[왜 견본 등록 방식인가]
견본 없이 "비슷한 목소리끼리 묶기"만 하면 기준값에 따라 한 사람으로 뭉치거나 여러 명으로 쪼개졌다.
견본과 비교하는 방식은 남·여 2인 대화 실측에서 45개 중 44개가 맞았다(2초 미만 발언 24개 중 23개).

[한계 — 전사본에도 "자동 추정"이라고 적는다]
- 두 사람이 동시에 말한 구간은 한 사람으로 붙는다.
- "네", "음" 같은 아주 짧은 말은 높낮이로만 가리고, 그것도 안 되면 바로 앞 발언의 사람을 따른다.
- 높낮이가 비슷한 사람들끼리는 짧은 말을 가리지 못한다.
- 등록하지 않은 사람의 말은 누구와도 충분히 닮지 않으면 '상대'로 남는다.

[준비물]
sherpa-onnx 와 numpy, 그리고 목소리 지문 모델 파일. `meeting voice setup` 이 설치한다.
이 기능을 쓰지 않으면(등록된 목소리가 없으면) 아무것도 필요 없고 이 파일의 무거운 부분은 불리지 않는다.
"""
from __future__ import annotations

import wave
from pathlib import Path

import config
import pitch

MODEL = Path.home() / ".cache" / "discord-recorder" / "speaker-eres2net-base.onnx"
MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx")
SAMPLE_RATE = 16000

# 이보다 짧은 발언은 목소리 지문이 불안정해서 판단하지 않는다.
MIN_SECONDS = 0.6
# 가장 가까운 견본과의 유사도가 이보다 낮으면 "등록된 사람이 아니다"로 본다.
# 실측: 등록된 사람의 발언은 하위 10% 가 0.51, 등록 안 된 사람의 발언은 최대 0.43 이었다.
MIN_SIMILARITY = 0.45
# 높낮이로 붙인 이름 뒤에 다는 표시. 전사본 머리말이 이 표시의 뜻을 설명한다.
ESTIMATE_MARK = "(추정)"
# 높낮이를 잴 때 발언 앞뒤로 더 듣는 길이. 전사기가 "네" 같은 말의 길이를 0.1초로 적는 일이 많아서 조금 넓혀 듣는다.
PITCH_MARGIN_MS = 100
# 목소리가 실린 조각(0.01초 간격)이 이보다 적으면 높낮이를 믿지 않는다.
# 실측: 조각이 10개 미만인 발언에서 남자 목소리가 308Hz 로 재지는 식의 엉뚱한 값이 나왔다.
MIN_VOICED_FRAMES = 10
# 견본에서 잰 높낮이 중 아래·위 10% 를 잘라 낸 가운데를 그 사람의 평소 범위로 본다.
PITCH_RANGE_PERCENTILES = (10, 90)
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
        samples = {name: _read_wav(path) for name, path in voices.items()}
        self._enrolled = {name: self._embed(audio) for name, audio in samples.items()}
        self._pitch_ranges = {name: self._pitch_range(audio) for name, audio in samples.items()}

    @staticmethod
    def _pitch_range(samples):
        """그 사람의 평소 높낮이 범위 (아래, 위). 견본에서 목소리를 못 찾으면 None."""
        import numpy as np
        pitches = pitch.voiced_pitches(samples)
        if len(pitches) < MIN_VOICED_FRAMES:
            return None
        low, high = np.percentile(pitches, PITCH_RANGE_PERCENTILES)
        return float(low), float(high)

    def _embed(self, samples):
        import numpy as np
        stream = self._extractor.create_stream()
        stream.accept_waveform(SAMPLE_RATE, samples)
        stream.input_finished()
        vector = np.array(self._extractor.compute(stream))
        return vector / np.linalg.norm(vector)  # 길이를 1로 맞춰 두면 내적이 곧 유사도(-1~1)다

    def closest(self, samples) -> tuple[str, bool]:
        """(지문이 가장 닮은 등록자의 이름, 그 사람이라고 할 만큼 충분히 닮았는가)."""
        vector = self._embed(samples)
        name, similarity = max(((n, float(vector @ e)) for n, e in self._enrolled.items()), key=lambda p: p[1])
        return name, similarity >= MIN_SIMILARITY

    def identify_by_pitch(self, samples) -> str | None:
        """높낮이가 딱 한 사람의 평소 범위에만 드는 경우 그 이름. 아무에게도 안 들거나 여럿에게 들면 None.

        가장 낮은 사람의 범위는 아래로, 가장 높은 사람의 범위는 위로 끝까지 열어 둔다.
        "네", "알겠습니다" 같은 맞장구는 길게 말할 때보다 낮게 깔리는 일이 많아서(실측: 견본 범위 100~155Hz 인 사람의
        맞장구가 81~98Hz), 범위를 견본 그대로 닫아 두면 가장 가리기 쉬운 발언을 놓친다.
        """
        import numpy as np
        pitches = pitch.voiced_pitches(samples)
        spans = {name: span for name, span in self._pitch_ranges.items() if span}
        if len(pitches) < MIN_VOICED_FRAMES or not spans:
            return None
        median = float(np.median(pitches))
        lowest = min(spans, key=lambda name: spans[name][0])
        highest = max(spans, key=lambda name: spans[name][1])
        matches = [name for name, (low, high) in spans.items()
                   if (name == lowest or low <= median) and (name == highest or median <= high)]
        return matches[0] if len(matches) == 1 else None


def label_segments(wav: Path, segments: list[dict]) -> list[str | None]:
    """segments(전사 조각, 시간순)마다 사람 이름 또는 None 을 돌려준다. 순서와 개수는 segments 와 같다."""
    identifier = Identifier(config.SPEAKERS)
    audio = _read_wav(wav)
    labels: list[str | None] = []
    for index, segment in enumerate(segments):
        start, end = segment["start_ms"], segment["end_ms"]
        long_enough = (end - start) / 1000 >= MIN_SECONDS
        # 지문은 충분히 긴 발언에서만 본다. closest 는 기준에 못 미쳐도 "누구를 더 닮았는지"는 알려 준다.
        closest, sure = (identifier.closest(audio[start * SAMPLE_RATE // 1000:end * SAMPLE_RATE // 1000])
                         if long_enough else (None, False))
        if sure:
            labels.append(closest)
            continue
        wide_start = max(0, start - PITCH_MARGIN_MS)
        by_pitch = identifier.identify_by_pitch(
            audio[wide_start * SAMPLE_RATE // 1000:(end + PITCH_MARGIN_MS) * SAMPLE_RATE // 1000])
        if by_pitch and closest in (None, by_pitch):  # 지문이 다른 사람을 가리키면 근거가 어긋난 것이라 붙이지 않는다
            labels.append(by_pitch + ESTIMATE_MARK)
            continue
        # 지문으로도 높낮이로도 못 가린 아주 짧은 말: 바로 앞 발언에 이어진 것이면 그 사람의 말로 본다.
        previous = segments[index - 1] if index else None
        if not long_enough and previous and start - previous["end_ms"] <= INHERIT_GAP_MS:
            labels.append(labels[-1])
        else:
            labels.append(None)
    return labels
