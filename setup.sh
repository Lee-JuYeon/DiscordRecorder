#!/bin/zsh
# 처음 한 번 실행하는 준비 스크립트.
#   1) 필요한 프로그램이 있는지 확인 (없으면 설치 명령을 알려준다. 대신 설치하지는 않는다)
#      회의록을 쓸 AI 에이전트는 사람마다 달라서 여기서 확인하지 않는다. ./meeting status 가 알려준다.
#   2) audioctl 빌드
#   3) 전사 모델과 VAD 모델 내려받기 (약 1.6GB)
#   4) config.json 이 없으면 예시를 복사
set -e
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

missing=0
check() {  # check <명령> <설치 방법>
  if ! command -v "$1" >/dev/null; then
    echo "✗ $1 없음 → $2"
    missing=1
  else
    echo "✓ $1"
  fi
}
check sox          "brew install sox"
check ffmpeg       "brew install ffmpeg"
check whisper-cli  "brew install whisper-cpp"
check swiftc       "xcode-select --install"
if ! system_profiler SPAudioDataType 2>/dev/null | grep -q "BlackHole"; then
  echo "✗ BlackHole 없음 → brew install blackhole-2ch (설치 후 재부팅이 필요할 수 있음)"
  missing=1
else
  echo "✓ BlackHole"
fi
if [ $missing -ne 0 ]; then
  echo "\n위 항목을 설치한 뒤 다시 실행하세요."
  exit 1
fi

echo "\naudioctl 빌드 중..."
mkdir -p bin state recordings
swiftc -O audioctl.swift -o bin/audioctl

model_dir="$HOME/.cache/whisper-cpp"
mkdir -p "$model_dir"
download() {  # download <파일 이름> <주소>
  if [ -f "$model_dir/$1" ]; then
    echo "✓ $1 (이미 있음)"
  else
    echo "$1 내려받는 중..."
    curl -L --fail --progress-bar -o "$model_dir/$1.part" "$2"
    mv "$model_dir/$1.part" "$model_dir/$1"
  fi
}
download ggml-large-v3-turbo.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin
download ggml-silero-v5.1.2.bin  https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v5.1.2.bin

if [ ! -f config.json ]; then
  cp config.example.json config.json
  echo "\nconfig.json 을 만들었습니다. 이름과 마이크를 맞게 고치세요."
fi

echo "\n준비 끝. 현재 상태:"
./meeting status
