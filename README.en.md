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
- Python 3.9 or later (no extra packages for the basics; `sherpa-onnx` and `numpy` only if you use speaker naming)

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
| `hotkey` | Global hotkey that starts and stops recording |
| `keep_recordings_days` | Days to keep the recordings. Older ones are deleted automatically. `0` keeps them forever |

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

## Telling the other participants apart (optional)

By default everyone on the other side shows up as one speaker. If you register a voice sample for each person, each utterance gets a name.

```
./meeting voice setup
./meeting voice add Minsu recordings/2026-12-03_200012 2:01-2:07 2:17-2:19
./meeting voice add Jiyoung recordings/2026-12-03_200012 0:58-1:11
```

1. Run `voice setup` once. It installs `sherpa-onnx` and `numpy` into an isolated environment inside this folder (`.venv`) and downloads a 38 MB model. Your system Python is left alone.
2. Record one meeting, then look at the timestamps in the transcript at the bottom of the minutes and pick spans where that person speaks alone and clearly.
3. Register them with `voice add <name> <recording name> <span>...`. A span is `m:ss-m:ss` or `seconds-seconds`, and you can give several. Ten to thirty seconds in total is enough.
4. Names appear from the next meeting on. To redo an existing recording, run `./meeting process recordings/<name>`.

`./meeting voice list` shows who is registered, and `./meeting voice remove <name>` deletes a sample.

Things to know:

- **It is an automatic guess.** On a broadcast conversation between one man and one woman, 44 of 45 utterances were labelled correctly. Expect more mistakes between people with similar voices.
- A span where two people talk at once is assigned to one of them.
- An utterance that is not close enough to anyone stays as the generic "others" name. Speech from unregistered people ends up there too.
- The minutes header says the names are an automatic guess from voice samples.
- Voice samples are stored in `voices/` and are not committed to git. Tell people before you register their voice.

## Menu bar app and hotkey

```
./meeting install
```

This builds a small menu bar app and registers it to launch at login.

**Hotkey:** one key press in any app starts and stops the recording. The default is `ctrl+opt+cmd+r`.

**Menu bar icon:** shows the current state.

| Icon | State |
|---|---|
| White circle | Idle |
| Red circle, blinking | Recording |
| Three dots | Transcribing or writing the minutes |
| Green check | Minutes ready (returns to idle once you open the menu) |
| Orange warning | Failed, or something needs your attention |

**Clicking the icon** shows:

- One status line: elapsed recording time, or the current step (`작업 중 (2/3): 상대 목소리 전사`)
- Start / stop recording
- Open the last minutes, the minutes folder, or the recordings folder
- Settings: current values (name, microphone, hotkey, minutes agent, output folder) and a link to the config file

A sound also plays on start, stop, and failure. macOS notifications are only a secondary signal, because they can be silenced by permissions or Focus.

The menu text is in Korean.

Notes:

- To change the hotkey, edit `hotkey` in `config.json` and run `./meeting install` again.
- Allowed keys: modifiers `ctrl` `opt` `cmd` `shift`, plus `a`-`z`, `0`-`9`, `f1`-`f19`
- A global hotkey wins over an app's own shortcut. If you pick `cmd+shift+r`, for example, your browser's hard reload stops working.
- Left and right modifier keys are not told apart.
- The first time you record, macOS asks whether "DiscordRecorder" may use the microphone. Allow it. It may ask again after a rebuild (`./meeting install`).
- No Accessibility permission is needed. The app receives no key presses other than the registered combination.
- To remove it: `./meeting uninstall`

## Commands

| Command | What it does |
|---|---|
| `./meeting toggle` | Starts if not recording; otherwise stops and writes the minutes |
| `./meeting status` | Shows readiness, recording state, and saved audio states |
| `./meeting install` / `uninstall` | Installs or removes the menu bar app (hotkey + status icon) |
| `./meeting press` | Sends the same signal as pressing the hotkey (to check the install) |
| `./meeting voice setup` / `add` / `list` / `remove` | Manages voice samples for telling the other participants apart |
| `./meeting restore` | Restores the normal audio settings only (after an abnormal exit) |
| `./meeting process recordings/<name>` | Rebuilds the transcript and minutes from an existing recording |

## Things to know

- **Every sound your Mac plays is recorded on the "others" side.** A video or music playing during the meeting ends up in the transcript.
- **By default there are two speakers: you and everyone else.** Other participants are recorded mixed into one file. To tell them apart, register voice samples (see "Telling the other participants apart").
- **On speakers, the other side's voice also reaches your microphone**, so the same words can be transcribed twice. Use earphones or a headset.
- **The volume keys do not work on the bundled output device.** Adjust the volume inside the call app during the meeting.
- **Nobody else sees a recording indicator.** Tell the participants before you record. Consent may be legally required where you live.
- Recordings stay in `recordings/` and are deleted automatically once they are older than `keep_recordings_days` (30 by default), the next time minutes are written. The minutes files are never deleted.

## Files

| File | Role |
|---|---|
| `meeting.py` | Commands and the overall flow |
| `audio_state.py` | Saves, switches, and restores the normal and meeting audio states |
| `audioctl.swift` | Changes default devices and creates the bundled output device (CoreAudio) |
| `recorder.py` | Records two files with sox |
| `menubar/` | Menu bar app source (hotkey, status icon, menu) |
| `menubar.py` | Builds the menu bar app and registers it as a login item |
| `transcribe.py` | whisper.cpp transcription and time-ordered merge |
| `speakers.py` / `voices.py` | Names the other side's utterances from voice samples; sample registration |
| `retention.py` | Prunes old recordings |
| `minutes.py` | Writes the minutes with the configured AI agent command |
| `config.py` | Defaults and `config.json` loading |

Code comments are in Korean.

## License

MIT
