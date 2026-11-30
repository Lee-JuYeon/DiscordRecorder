# DiscordRecorder

[한국어](README.md)

A macOS tool that takes a Discord voice meeting from **recording → transcript → meeting minutes** with a single command.
It does not use a bot. It records the sound coming out of your Mac and your own microphone directly.

```
./meeting toggle   # start recording
./meeting toggle   # stop → transcribe → write the minutes as a markdown file
```

It works the same way with any call app that plays sound on your Mac.

## How it works

1. **Start:** saves your current default input and output devices, then switches the output to a bundle of "the device you were listening on + BlackHole". You hear the call as usual, and the same sound also goes to the recorder.
2. **Record:** writes two files, your microphone (`me`) and the sound from your Mac (`others`).
3. **Stop:** closes the recording and restores the audio settings you had before.
4. **Transcribe:** whisper.cpp transcribes each file, and the two are merged in time order.
5. **Minutes:** an AI agent installed on your Mac (Claude Code by default) turns the transcript into minutes and saves a markdown file.

Recording and transcription happen entirely on your Mac. Only the transcript text is sent to the agent you chose.
This tool ships with no AI account or key. **It calls whatever agent is logged in on your own machine, so the account and the cost are yours.**

## Requirements

- macOS (checked on Apple Silicon, macOS 15)
- [BlackHole](https://github.com/ExistentialAudio/BlackHole) 2ch or 16ch
- `sox`, `ffmpeg`, `whisper-cpp` (Homebrew)
- Xcode command line tools (`swiftc`)
- A command-line AI agent to write the minutes. The default is [Claude Code](https://claude.com/claude-code), logged in. You can swap it.
- Python 3.9 or later (no extra packages)

## Install

```
brew install sox ffmpeg whisper-cpp blackhole-2ch
git clone <this repository>
cd DiscordRecorder
./setup.sh
```

`setup.sh` checks the requirements, builds the audio switching tool, and downloads the transcription model (about 1.6 GB) to `~/.cache/whisper-cpp/`.

Then edit `config.json`.

| Key | Meaning |
|---|---|
| `my_name` / `others_name` | Names shown in the minutes |
| `mic_name` | Microphone for your own voice. Empty means the default input at start time |
| `loopback_name` | `BlackHole 2ch` or `BlackHole 16ch` |
| `language` | Transcription language code (`ko`, `en`, ...) |
| `minutes_command` | The AI agent command that writes the minutes (see below) |
| `output_dir` | Folder for the minutes file |

Finally, **set the input and output device to "Default" in your call app's voice settings**. If they are pinned to a specific device, the other side will not be recorded.

The default language is Korean, and `minutes_prompt.md` is written in Korean. For another language, set `language` and rewrite `minutes_prompt.md`.

## Choosing the agent that writes the minutes

`minutes_command` can be **any command that reads the prompt from standard input and writes the answer to standard output**.

```json
"minutes_command": "claude -p --model sonnet --tools \"\" --strict-mcp-config --no-session-persistence"
```

```json
"minutes_command": "ollama run llama3.1"
```

- The default runs Claude Code once with all tools turned off. Add `--model <name>` to pick a model.
- For another agent, check how that tool takes a prompt on standard input.
- `./meeting status` tells you whether the command was found.

## Using a keyboard shortcut

You can bind it with the built-in Shortcuts app.

1. Shortcuts → new shortcut → add the "Run Shell Script" action
2. Enter `<install path>/meeting toggle`
3. In the shortcut details, choose "Add Keyboard Shortcut"

The first time it runs, macOS may ask for microphone access. Allow it.

## Commands

| Command | What it does |
|---|---|
| `./meeting toggle` | Starts if not recording; otherwise stops and writes the minutes |
| `./meeting status` | Shows readiness, recording state, and saved audio states |
| `./meeting restore` | Restores the normal audio settings only (after an abnormal exit) |
| `./meeting process recordings/<name>` | Rebuilds the transcript and minutes from an existing recording |

## Things to know

- **Every sound your Mac plays is recorded on the "others" side.** A video or music playing during the meeting ends up in the transcript.
- **There are only two speakers: you and everyone else.** Other participants are mixed into one track and are not told apart.
- **On speakers, the other side's voice also reaches your microphone**, so the same words can be transcribed twice. Use earphones or a headset.
- **The volume keys do not work on the bundled output device.** Adjust the volume inside the call app during the meeting.
- **Nobody else sees a recording indicator.** Tell the participants before you record. Consent may be legally required where you live.
- Recordings accumulate in `recordings/`. Delete them yourself when you no longer need them.

## Files

| File | Role |
|---|---|
| `meeting.py` | Commands and the overall flow |
| `audio_state.py` | Saves, switches, and restores the normal and meeting audio states |
| `audioctl.swift` | Changes default devices and creates the bundled output device (CoreAudio) |
| `recorder.py` | Records two files with sox |
| `transcribe.py` | whisper.cpp transcription and time-ordered merge |
| `minutes.py` | Writes the minutes with the configured AI agent command |
| `config.py` | Defaults and `config.json` loading |

Code comments are in Korean.

## License

MIT
