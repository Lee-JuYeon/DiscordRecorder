"""소리에서 목소리 높낮이(1초에 성대가 떨리는 횟수, Hz)를 잰다.

[왜 있는가]
목소리 지문(speakers.py)은 1초쯤은 말해야 안정적이라 "네", "알겠습니다" 같은 짧은 말은 가리지 못한다.
높낮이는 0.1초만 말해도 잴 수 있어서, 지문으로 판단하지 못한 발언을 가리는 두 번째 근거로 쓴다.

[부르는 곳]
speakers.Identifier — 견본에서 사람마다 높낮이 범위를 재 두고, 발언의 높낮이와 비교한다.

[재는 법]
소리를 0.04초 조각으로 잘라, 조각마다 "얼마만큼 밀었을 때 자기 자신과 가장 잘 겹치는가"(자기상관)를 본다.
그 밀린 길이가 성대가 한 번 떨리는 시간이다. 조용한 조각과 목소리가 아닌 조각(겹침이 약한 조각)은 버린다.

[주의]
- 16kHz 한 채널 소리(-1~1 실수 배열)를 받는다. speakers._read_wav 가 주는 형식이다.
- 두 사람이 겹쳐 말한 곳과 잡음이 큰 곳에서는 엉뚱한 값이 섞인다. 그래서 조각 하나의 값이 아니라
  여러 조각의 분포(가운데 값, 범위)로만 쓴다.
"""
from __future__ import annotations

SAMPLE_RATE = 16000
FRAME = 640          # 조각 길이 0.04초. 가장 낮은 목소리(70Hz)도 두 번 넘게 떨리는 길이
HOP = 160            # 조각을 0.01초씩 옮겨 가며 잰다
LOWEST_HZ = 70       # 사람 말소리 높낮이의 아래·위 끝. 이 밖은 목소리로 보지 않는다
HIGHEST_HZ = 350
MIN_LOUDNESS = 0.005     # 이보다 조용한 조각은 말하는 중이 아니다
MIN_PERIODICITY = 0.5    # 자기상관 봉우리가 이보다 약하면 목소리(유성음)가 아니다


def voiced_pitches(samples):
    """목소리가 실린 조각마다의 높낮이(Hz)를 배열로 돌려준다. 목소리가 없으면 빈 배열."""
    import numpy as np
    shortest, longest = SAMPLE_RATE // HIGHEST_HZ, SAMPLE_RATE // LOWEST_HZ
    pitches = []
    for start in range(0, len(samples) - FRAME, HOP):
        frame = samples[start:start + FRAME]
        if np.sqrt(np.mean(frame ** 2)) < MIN_LOUDNESS:
            continue
        frame = frame - frame.mean()
        overlap = np.correlate(frame, frame, "full")[FRAME - 1:]  # overlap[k] = k 만큼 밀었을 때 겹치는 정도
        lag = shortest + int(np.argmax(overlap[shortest:longest]))
        if overlap[lag] / (overlap[0] + 1e-9) > MIN_PERIODICITY:
            pitches.append(SAMPLE_RATE / lag)
    return np.array(pitches)
