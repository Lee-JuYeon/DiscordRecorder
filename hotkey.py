"""전역 단축키 도우미(hotkey.swift)를 빌드하고, 로그인할 때 자동으로 뜨도록 등록·해제한다.

    meeting hotkey install     빌드 + 등록 + 바로 실행. 단축키는 config.json 의 hotkey
    meeting hotkey uninstall   등록 해제 + 종료
    meeting hotkey status      등록 여부와 실행 여부
    meeting hotkey test        단축키를 누른 것과 같은 신호를 보낸다 (설치 확인용)

[등록 방식]
~/Library/LaunchAgents/ 에 plist 를 하나 두면 macOS 가 로그인할 때마다 도우미를 띄우고, 죽으면 다시 띄운다.
지우려면 uninstall 한 번이면 된다. 그 밖에 시스템에 남기는 것은 없다.
"""
from __future__ import annotations

import os
import plistlib
import subprocess
from pathlib import Path

import config

LABEL = "com.discordrecorder.hotkey"
APP = config.ROOT / "bin" / "DiscordRecorderHotkey.app"
EXECUTABLE = APP / "Contents" / "MacOS" / "DiscordRecorderHotkey"
AGENT_PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
LOG = config.STATE_DIR / "hotkey.log"


class HotkeyError(RuntimeError):
    pass


def _domain() -> str:
    return f"gui/{os.getuid()}"


def _run(*command: str) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True)


def build() -> None:
    (APP / "Contents" / "MacOS").mkdir(parents=True, exist_ok=True)
    info = {
        "CFBundleIdentifier": LABEL,
        "CFBundleName": "DiscordRecorderHotkey",
        "CFBundleExecutable": "DiscordRecorderHotkey",
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "LSUIElement": True,  # Dock 에 나타나지 않는다
        # 마이크 권한 창에 표시되는 문장. 이 항목이 없으면 macOS 가 권한을 묻지 않고 녹음을 막는다.
        "NSMicrophoneUsageDescription": "Records your microphone and call audio for meeting minutes.",
    }
    with open(APP / "Contents" / "Info.plist", "wb") as file:
        plistlib.dump(info, file)

    result = _run("swiftc", "-O", str(config.ROOT / "hotkey.swift"), "-o", str(EXECUTABLE))
    if result.returncode != 0:
        raise HotkeyError("단축키 도우미 빌드 실패:\n" + result.stderr.strip())
    # 서명이 있어야 macOS 가 이 앱에 준 마이크 권한을 다음 실행에도 기억한다. 개발자 계정 없이 되는 임시 서명.
    result = _run("codesign", "--force", "--sign", "-", str(APP))
    if result.returncode != 0:
        raise HotkeyError("단축키 도우미 서명 실패:\n" + result.stderr.strip())


def is_loaded() -> bool:
    return _run("launchctl", "print", f"{_domain()}/{LABEL}").returncode == 0


def pid() -> int | None:
    result = _run("launchctl", "print", f"{_domain()}/{LABEL}")
    for line in result.stdout.splitlines():
        if line.strip().startswith("pid ="):
            return int(line.split("=")[1])
    return None


def install() -> str:
    """빌드하고 등록한 뒤 안내 문장을 돌려준다."""
    if not config.HOTKEY:
        raise HotkeyError("config.json 의 hotkey 가 비어 있습니다.")
    build()
    if is_loaded():
        _run("launchctl", "bootout", f"{_domain()}/{LABEL}")

    config.STATE_DIR.mkdir(exist_ok=True)
    AGENT_PLIST.parent.mkdir(parents=True, exist_ok=True)
    agent = {
        "Label": LABEL,
        "ProgramArguments": [str(EXECUTABLE), config.HOTKEY, str(config.ROOT / "meeting")],
        "RunAtLoad": True,
        # 정상 종료(등록 실패 등 스스로 끝낸 경우)면 다시 띄우지 않고, 비정상 종료일 때만 다시 띄운다.
        "KeepAlive": {"SuccessfulExit": False},
        "LimitLoadToSessionType": "Aqua",  # 화면 로그인 세션에서만 (단축키와 알림이 거기서만 동작)
        "StandardOutPath": str(LOG),
        "StandardErrorPath": str(LOG),
    }
    with open(AGENT_PLIST, "wb") as file:
        plistlib.dump(agent, file)

    result = _run("launchctl", "bootstrap", _domain(), str(AGENT_PLIST))
    if result.returncode != 0:
        raise HotkeyError("단축키 도우미 등록 실패: " + result.stderr.strip())
    return f"단축키 {config.HOTKEY} 등록 완료. 처음 녹음할 때 마이크 권한을 묻는 창이 뜨면 허용하세요."


def uninstall() -> str:
    if is_loaded():
        _run("launchctl", "bootout", f"{_domain()}/{LABEL}")
    if AGENT_PLIST.exists():
        AGENT_PLIST.unlink()
    return "단축키 도우미를 해제했습니다."


def status() -> str:
    if not AGENT_PLIST.exists():
        return "단축키: 설치 안 됨 (meeting hotkey install)"
    running = pid()
    if running:
        return f"단축키: {config.HOTKEY} 동작 중 (pid {running})"
    detail = LOG.read_text().strip().splitlines()[-1] if LOG.exists() and LOG.read_text().strip() else "로그 없음"
    return f"단축키: 등록됐지만 실행 중이 아님 — {detail}"


def test() -> str:
    running = pid()
    if not running:
        raise HotkeyError("단축키 도우미가 실행 중이 아닙니다.")
    _run("kill", "-USR1", str(running))
    return "단축키를 누른 것과 같은 신호를 보냈습니다."
