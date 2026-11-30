// hotkey — 전역 단축키를 누르면 `meeting toggle` 을 실행하는 작은 백그라운드 앱.
//
// [왜 필요한가]
// 맥의 "단축어" 앱은 단축어 생성과 키 지정을 명령줄로 할 수 없어서 설치를 자동화할 수 없다.
// 이 앱은 로그인할 때 자동으로 떠서(LaunchAgent) 단축키 하나만 지켜본다. 화면에는 아무것도 띄우지 않는다.
//
// [전체 흐름에서의 위치]
// `meeting hotkey install` (hotkey.py) 이 이 파일을 .app 으로 빌드하고 LaunchAgent 로 등록한다.
// 단축키를 누르면 → 이 앱이 `meeting toggle` 실행 → 녹음 시작 또는 종료.
//
// [왜 실행 파일 하나가 아니라 .app 인가]
// 녹음은 마이크 권한이 필요하고, macOS 는 권한을 "처음 실행을 시작한 앱"에 묻는다.
// 단축키로 시작하면 그 앱이 바로 이 도우미다. Info.plist 에 마이크 사용 이유가 적힌 .app 이어야
// 권한 창이 제대로 뜬다. (Info.plist 는 hotkey.py 가 만든다.)
//
// [접근성 권한이 필요 없는 이유]
// 키 입력을 엿보는 방식(이벤트 탭)이 아니라, 시스템에 "이 조합을 누르면 알려 달라"고 등록하는
// Carbon RegisterEventHotKey 를 쓴다. 등록한 조합 말고는 어떤 키 입력도 받지 않는다.
//
// 실행: hotkey <단축키> <meeting 실행 파일 경로>      예) hotkey ctrl+opt+cmd+r /path/to/meeting
// 시험: kill -USR1 <pid> 를 보내면 단축키를 누른 것과 똑같이 동작한다.

import AppKit
import Carbon.HIToolbox

func fail(_ message: String) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(1)
}

// 글자·숫자·기능키의 맥 키 번호. 키보드 배열(한글/영문)과 상관없이 같은 자리의 키를 가리킨다.
let keyCodes: [String: Int] = [
    "a": kVK_ANSI_A, "b": kVK_ANSI_B, "c": kVK_ANSI_C, "d": kVK_ANSI_D, "e": kVK_ANSI_E,
    "f": kVK_ANSI_F, "g": kVK_ANSI_G, "h": kVK_ANSI_H, "i": kVK_ANSI_I, "j": kVK_ANSI_J,
    "k": kVK_ANSI_K, "l": kVK_ANSI_L, "m": kVK_ANSI_M, "n": kVK_ANSI_N, "o": kVK_ANSI_O,
    "p": kVK_ANSI_P, "q": kVK_ANSI_Q, "r": kVK_ANSI_R, "s": kVK_ANSI_S, "t": kVK_ANSI_T,
    "u": kVK_ANSI_U, "v": kVK_ANSI_V, "w": kVK_ANSI_W, "x": kVK_ANSI_X, "y": kVK_ANSI_Y,
    "z": kVK_ANSI_Z,
    "0": kVK_ANSI_0, "1": kVK_ANSI_1, "2": kVK_ANSI_2, "3": kVK_ANSI_3, "4": kVK_ANSI_4,
    "5": kVK_ANSI_5, "6": kVK_ANSI_6, "7": kVK_ANSI_7, "8": kVK_ANSI_8, "9": kVK_ANSI_9,
    "f1": kVK_F1, "f2": kVK_F2, "f3": kVK_F3, "f4": kVK_F4, "f5": kVK_F5, "f6": kVK_F6,
    "f7": kVK_F7, "f8": kVK_F8, "f9": kVK_F9, "f10": kVK_F10, "f11": kVK_F11, "f12": kVK_F12,
    "f13": kVK_F13, "f14": kVK_F14, "f15": kVK_F15, "f16": kVK_F16, "f17": kVK_F17,
    "f18": kVK_F18, "f19": kVK_F19,
]

let modifierFlags: [String: Int] = [
    "cmd": cmdKey, "command": cmdKey,
    "opt": optionKey, "option": optionKey, "alt": optionKey,
    "ctrl": controlKey, "control": controlKey,
    "shift": shiftKey,
]

/// "ctrl+opt+cmd+r" → (키 번호, 보조키 묶음). 형식이 틀리면 이유를 알리고 끝낸다.
func parseHotkey(_ text: String) -> (keyCode: UInt32, modifiers: UInt32) {
    var modifiers = 0
    var keyCode: Int?
    for part in text.lowercased().split(separator: "+").map(String.init) {
        if let flag = modifierFlags[part] {
            modifiers |= flag
        } else if let code = keyCodes[part], keyCode == nil {
            keyCode = code
        } else {
            fail("단축키를 읽지 못했습니다: '\(part)' (예: ctrl+opt+cmd+r)")
        }
    }
    guard let code = keyCode else { fail("단축키에 글자·숫자·기능키가 하나 있어야 합니다: \(text)") }
    // 보조키 없는 글자·숫자 키는 평소 타이핑을 전부 가로채므로 막는다. 기능키(F1~F19)만 단독 허용.
    if modifiers == 0 && !text.lowercased().hasPrefix("f") {
        fail("글자·숫자 키는 보조키(ctrl/opt/cmd/shift)와 함께 써야 합니다: \(text)")
    }
    return (UInt32(code), UInt32(modifiers))
}

let arguments = CommandLine.arguments
guard arguments.count == 3 else { fail("사용법: hotkey <단축키> <meeting 실행 파일 경로>") }
let hotkey = parseHotkey(arguments[1])
let meetingPath = arguments[2]

/// 단축키가 눌릴 때마다 호출된다. toggle 은 금방 끝나므로(전사는 따로 뒤에서 돈다) 끝날 때까지 기다리지 않는다.
func runToggle() {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: meetingPath)
    process.arguments = ["toggle"]
    do {
        try process.run()
    } catch {
        FileHandle.standardError.write("meeting 실행 실패: \(error)\n".data(using: .utf8)!)
    }
}

// Dock 과 메뉴 막대에 나타나지 않는 백그라운드 앱으로 실행한다.
let app = NSApplication.shared
app.setActivationPolicy(.accessory)

var eventType = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in
    runToggle()
    return noErr
}, 1, &eventType, nil, nil)

var hotKeyRef: EventHotKeyRef?
let hotKeyID = EventHotKeyID(signature: OSType(0x4452_4543), id: 1)  // 'DREC'
let status = RegisterEventHotKey(hotkey.keyCode, hotkey.modifiers, hotKeyID,
                                 GetApplicationEventTarget(), 0, &hotKeyRef)
if status != noErr {
    // 다른 앱이 같은 조합을 이미 등록해 둔 경우가 대부분이다.
    fail("단축키를 등록하지 못했습니다 (\(status)). 다른 조합을 config.json 의 hotkey 에 적어 보세요.")
}

// SIGUSR1 을 받으면 단축키를 누른 것과 같은 동작을 한다. 키를 누르지 않고 설치를 확인하는 용도.
signal(SIGUSR1, SIG_IGN)
let signalSource = DispatchSource.makeSignalSource(signal: SIGUSR1, queue: .main)
signalSource.setEventHandler { runToggle() }
signalSource.resume()

app.run()
