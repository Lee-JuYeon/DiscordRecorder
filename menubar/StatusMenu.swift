// StatusMenu — 메뉴 막대 아이콘을 눌렀을 때 나오는 메뉴.
//
//   (지금 상태 한 줄: 대기 중 / 녹음 중 03:12 / 작업 중 (2/3): 상대 목소리 전사 / 회의록 완성)
//   녹음 시작 또는 녹음 종료
//   ─────────
//   마지막 회의록 열기
//   회의록 폴더 열기
//   녹음 폴더 열기
//   ─────────
//   설정 ▸ (현재 값 보기, 설정 파일 열기)
//   ─────────
//   종료
//
// 메뉴는 열릴 때마다 새로 만든다. 설정 파일을 고친 직후에도 항상 최신 값이 보인다.

import AppKit

final class StatusMenu: NSObject, NSMenuDelegate {
    let menu = NSMenu()
    private let command: MeetingCommand

    init(command: MeetingCommand) {
        self.command = command
        super.init()
        menu.delegate = self
        menu.autoenablesItems = false
    }

    // MARK: 메뉴 만들기

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let phase = MeetingPhase.read(from: command.stateDirectory)
        let info = AppInfo.load(using: command)

        for line in statusLines(phase) { menu.addItem(label(line)) }
        if let missing = info?.missing, !missing.isEmpty {
            for problem in missing { menu.addItem(label("⚠ " + problem)) }
        }

        var isRecording = false
        if case .recording = phase { isRecording = true }
        let hotkeyHint = info.map { "   (\($0.hotkey))" } ?? ""
        menu.addItem(action(isRecording ? "녹음 종료" + hotkeyHint : "녹음 시작" + hotkeyHint, #selector(toggle)))

        menu.addItem(.separator())
        let last = action("마지막 회의록 열기", #selector(openLastMinutes))
        last.isEnabled = MeetingPhase.lastMinutesPath(in: command.stateDirectory) != nil
        menu.addItem(last)
        if let info = info {
            menu.addItem(action("회의록 폴더 열기 — \(shorten(info.outputDir))", #selector(openOutputDirectory)))
            menu.addItem(action("녹음 폴더 열기", #selector(openRecordingsDirectory)))
            menu.addItem(.separator())
            menu.addItem(settingsItem(info))
        }
        menu.addItem(.separator())
        menu.addItem(action("종료", #selector(quit)))

        // 메뉴를 열었으면 새 결과를 확인한 것으로 본다. 아이콘이 대기 모양으로 돌아간다.
        if case .finished = phase { MeetingPhase.markSeen(in: command.stateDirectory) }
    }

    private func statusLines(_ phase: MeetingPhase) -> [String] {
        switch phase {
        case .idle:
            return ["대기 중"]
        case .recording(let since):
            let seconds = Int(Date().timeIntervalSince(since))
            return [String(format: "● 녹음 중 %02d:%02d", seconds / 60, seconds % 60)]
        case .processing(let step, let index, let total):
            return [total > 0 ? "작업 중 (\(index)/\(total)): \(step)" : "작업 중: \(step)"]
        case .finished(let ok, let message):
            // 긴 안내문은 메뉴 폭을 넘기지 않게 여러 줄로 나눈다.
            return [ok ? "✓ 회의록 완성" : "⚠ 확인 필요"] + (ok ? [] : wrap(message, width: 44))
        }
    }

    private func settingsItem(_ info: AppInfo) -> NSMenuItem {
        let submenu = NSMenu()
        submenu.autoenablesItems = false
        submenu.addItem(label("내 이름: \(info.myName)"))
        submenu.addItem(label("마이크: \(info.micName.isEmpty ? "(그때의 기본 입력)" : info.micName)"))
        submenu.addItem(label("가상 장치: \(info.loopbackName)"))
        submenu.addItem(label("단축키: \(info.hotkey)"))
        submenu.addItem(label("회의록 에이전트: \(shorten(info.minutesCommand, limit: 44))"))
        submenu.addItem(label("회의록 폴더: \(shorten(info.outputDir))"))
        submenu.addItem(label("목소리 구분: " + (info.speakers.isEmpty ? "등록 없음" : info.speakers.joined(separator: ", "))))
        submenu.addItem(label(info.keepRecordingsDays > 0 ? "녹음 보관: \(info.keepRecordingsDays)일" : "녹음 보관: 지우지 않음"))
        submenu.addItem(.separator())
        submenu.addItem(action("설정 파일 열기…", #selector(openConfig)))
        submenu.addItem(label("단축키를 바꾼 뒤에는 ./meeting install 을 다시 실행"))
        let item = NSMenuItem(title: "설정", action: nil, keyEquivalent: "")
        item.submenu = submenu
        return item
    }

    private func label(_ title: String) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        item.isEnabled = false
        return item
    }

    private func action(_ title: String, _ selector: Selector) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: selector, keyEquivalent: "")
        item.target = self
        return item
    }

    private func shorten(_ text: String, limit: Int = 40) -> String {
        let home = NSHomeDirectory()
        let short = text.hasPrefix(home) ? "~" + text.dropFirst(home.count) : text
        return short.count > limit ? String(short.prefix(limit - 1)) + "…" : short
    }

    private func wrap(_ text: String, width: Int) -> [String] {
        var lines: [String] = []
        var current = ""
        for word in text.split(separator: " ") {
            if current.count + word.count + 1 > width, !current.isEmpty {
                lines.append(current)
                current = ""
            }
            current += (current.isEmpty ? "" : " ") + word
        }
        if !current.isEmpty { lines.append(current) }
        return lines
    }

    // MARK: 동작

    @objc private func toggle() { command.start(["toggle"]) }

    @objc private func openLastMinutes() {
        guard let path = MeetingPhase.lastMinutesPath(in: command.stateDirectory) else { return }
        NSWorkspace.shared.open(URL(fileURLWithPath: path))
    }

    @objc private func openOutputDirectory() { open(\.outputDir) }
    @objc private func openRecordingsDirectory() { open(\.recordingsDir) }
    @objc private func openConfig() { open(\.configPath) }

    private func open(_ keyPath: KeyPath<AppInfo, String>) {
        guard let info = AppInfo.load(using: command) else { return }
        NSWorkspace.shared.open(URL(fileURLWithPath: info[keyPath: keyPath]))
    }

    /// 앱만 끈다. 로그인하면 다시 뜬다. 완전히 없애려면 `meeting uninstall`.
    @objc private func quit() { NSApp.terminate(nil) }
}
