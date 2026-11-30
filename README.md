# DiscordRecorder

[English](README.en.md)

디스코드 음성 회의를 **맥에서 녹음 → 글로 옮기기 → 회의록 작성**까지 명령 한 번으로 처리하는 도구입니다.
봇을 서버에 초대하지 않고, 내 컴퓨터에서 나는 소리와 내 마이크를 직접 녹음합니다.

```
./meeting toggle   # 녹음 시작
./meeting toggle   # 녹음 종료 → 전사 → 회의록 md 생성
```

디스코드가 아니어도 맥에서 소리가 나는 통화 앱이면 똑같이 동작합니다.

## 동작 방식

1. **시작:** 지금의 기본 입력·출력 장치를 저장하고, 출력을 "듣던 장치 + BlackHole" 묶음으로 바꿉니다. 나는 평소처럼 듣고, 같은 소리가 녹음 쪽으로도 갑니다.
2. **녹음:** 두 파일로 나눠 녹음합니다. 내 마이크(`me`)와 컴퓨터에서 나는 소리(`others`)입니다.
3. **종료:** 녹음을 닫고 오디오 설정을 시작 전 상태로 되돌립니다.
4. **전사:** whisper.cpp로 두 파일을 각각 글로 옮기고 시간 순서대로 합칩니다.
5. **회의록:** 내 컴퓨터에 설치된 AI 에이전트(기본값은 Claude Code)가 전사본을 회의록으로 정리해 md 파일로 저장합니다.

녹음과 전사는 전부 내 맥 안에서 처리됩니다. 전사된 글만 회의록 작성을 위해 내가 고른 에이전트로 보내집니다.
이 도구는 AI 계정이나 키를 내장하지 않습니다. **각자 자기 컴퓨터에 로그인돼 있는 에이전트를 부르므로 비용과 계정은 쓰는 사람의 것입니다.**

## 필요한 것

- macOS (Apple Silicon에서 확인. macOS 15)
- [BlackHole](https://github.com/ExistentialAudio/BlackHole) 2ch 또는 16ch
- `sox`, `ffmpeg`, `whisper-cpp` (Homebrew)
- Xcode 명령줄 도구 (`swiftc`)
- 회의록을 쓸 AI 에이전트 명령줄 도구. 기본값은 [Claude Code](https://claude.com/claude-code)(로그인 상태)이고, 다른 것으로 바꿀 수 있습니다
- Python 3.9 이상 (추가 패키지 없음)

## 설치

```
brew install sox ffmpeg whisper-cpp blackhole-2ch
git clone <이 저장소>
cd DiscordRecorder
./setup.sh
```

`setup.sh`는 준비물을 확인하고, 오디오 전환 도구를 빌드하고, 전사 모델(약 1.6GB)을 `~/.cache/whisper-cpp/`에 내려받습니다.

그다음 `config.json`을 고칩니다.

| 항목 | 뜻 |
|---|---|
| `my_name` / `others_name` | 회의록에 표시할 이름 |
| `mic_name` | 내 목소리를 녹음할 마이크. 비우면 그때의 기본 입력 |
| `loopback_name` | `BlackHole 2ch` 또는 `BlackHole 16ch` |
| `language` | 전사 언어 코드 (`ko`, `en` 등) |
| `minutes_command` | 회의록을 쓸 AI 에이전트 명령 (아래 참고) |
| `output_dir` | 회의록 md를 둘 폴더 |
| `hotkey` | 녹음 시작/종료 전역 단축키 |

마지막으로 **통화 앱의 음성 설정에서 입력·출력 장치를 "Default(기본값)"로** 둡니다. 특정 장치로 고정돼 있으면 상대 목소리가 녹음되지 않습니다.

## 회의록을 쓸 에이전트 바꾸기

`minutes_command`에는 **지시문을 표준 입력으로 받고 답을 표준 출력으로 내는 명령**이면 무엇이든 넣을 수 있습니다.

```json
"minutes_command": "claude -p --model sonnet --tools \"\" --strict-mcp-config --no-session-persistence"
```

```json
"minutes_command": "ollama run llama3.1"
```

- 기본값은 Claude Code를 도구 없이 한 번 실행하는 명령입니다. 모델을 고르려면 `--model <이름>`을 더합니다.
- 다른 에이전트를 쓸 때는 그 도구가 표준 입력을 지시문으로 받는 방식을 확인해서 적습니다.
- 준비가 됐는지는 `./meeting status`가 알려줍니다.

## 단축키로 쓰기

```
./meeting hotkey install
```

이 명령이 작은 백그라운드 도우미를 빌드하고, 로그인할 때마다 자동으로 뜨도록 등록합니다. 그다음부터는 어느 앱에서든 단축키 한 번으로 녹음을 시작하고 끝냅니다.

- 기본 단축키는 `ctrl+opt+cmd+r`입니다. `config.json`의 `hotkey`를 고친 뒤 `./meeting hotkey install`을 다시 실행하면 바뀝니다.
- 쓸 수 있는 키: 보조키 `ctrl` `opt` `cmd` `shift`, 그리고 `a`-`z`, `0`-`9`, `f1`-`f19`
- 전역 단축키는 앱 자체의 단축키보다 먼저 잡힙니다. 예를 들어 `cmd+shift+r`로 정하면 브라우저의 강력 새로고침이 동작하지 않게 됩니다.
- 왼쪽·오른쪽 보조키는 구분하지 않습니다.
- 처음 녹음할 때 macOS가 "DiscordRecorderHotkey"의 마이크 접근을 물으면 허용합니다.
- 접근성 권한은 필요 없습니다. 등록한 조합 외의 키 입력은 받지 않습니다.
- 해제: `./meeting hotkey uninstall`

## 명령

| 명령 | 하는 일 |
|---|---|
| `./meeting toggle` | 녹음 중이 아니면 시작, 녹음 중이면 끝내고 회의록 작성 |
| `./meeting status` | 준비 상태, 녹음 여부, 저장된 오디오 상태 보기 |
| `./meeting hotkey install` / `uninstall` / `status` / `test` | 전역 단축키 등록·해제·확인 |
| `./meeting restore` | 오디오 설정만 평소 상태로 되돌리기 (비정상 종료 뒤) |
| `./meeting process recordings/<이름>` | 이미 있는 녹음으로 전사·회의록 다시 만들기 |

## 알아둘 점

- **맥에서 나는 모든 소리가 "상대" 쪽에 녹음됩니다.** 회의 중에 다른 영상이나 음악을 틀면 전사에 섞입니다.
- **화자는 "나 / 나머지" 두 가지뿐입니다.** 상대 여러 명은 한 줄로 섞여서 누가 말했는지 구분하지 않습니다.
- **스피커로 들으면 상대 목소리가 내 마이크에도 들어가** 같은 말이 두 번 전사될 수 있습니다. 이어폰이나 헤드셋을 권합니다.
- **묶음 출력 장치에서는 키보드 음량 키가 동작하지 않습니다.** 회의 동안은 통화 앱 안에서 음량을 조절합니다.
- **상대에게 녹음 표시가 뜨지 않습니다.** 녹음한다는 사실을 참석자에게 먼저 알리세요. 지역에 따라 동의가 법적으로 필요할 수 있습니다.
- 녹음 원본은 `recordings/`에 계속 쌓입니다. 필요 없으면 직접 지웁니다.

## 회의록 양식 바꾸기

`minutes_prompt.md`가 에이전트에게 주는 지시문입니다. 이 파일을 고치면 양식과 언어가 바뀝니다.

## 파일 구성

| 파일 | 역할 |
|---|---|
| `meeting.py` | 명령 처리와 전체 흐름 |
| `audio_state.py` | 평소/회의 오디오 상태 저장·전환·복원 |
| `audioctl.swift` | 기본 장치 변경과 묶음 출력 장치 생성 (CoreAudio) |
| `recorder.py` | sox로 두 파일 녹음 |
| `hotkey.swift` / `hotkey.py` | 전역 단축키 도우미와 그 설치 |
| `transcribe.py` | whisper.cpp 전사와 시간순 합치기 |
| `minutes.py` | 설정된 AI 에이전트 명령으로 회의록 작성 |
| `config.py` | 기본 설정과 `config.json` 읽기 |

## 라이선스

MIT
