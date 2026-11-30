// StatusIndicator — 메뉴 막대 아이콘. 항상 떠 있고, 상태에 따라 모양이 바뀐다.
//
//   ○ (점 있는 원)     대기 중
//   ● 빨강, 깜빡임     녹음 중
//   … (점 세 개 원)    전사·회의록 작성 중
//   ✓ (체크 원)       새 회의록 완성. 메뉴를 열면 대기 모양으로 돌아간다
//   ⚠ 주황            실패했거나 확인할 점이 있음
//
// [왜 맥 알림이 아니라 메뉴 막대인가]
// 스크립트가 띄우는 맥 알림은 "스크립트 편집기"의 알림 권한과 집중 모드에 따라 조용히 사라진다.
// 녹음이 되고 있는지는 반드시 눈에 보여야 하므로, 권한이 필요 없는 메뉴 막대 아이콘을 쓴다.
//
// 아이콘을 누르면 나오는 메뉴는 StatusMenu.swift 가 만든다.

import AppKit

final class StatusIndicator {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    private let stateDirectory: URL
    private var timer: Timer?
    private var blinkOn = true

    init(stateDirectory: URL, menu: NSMenu) {
        self.stateDirectory = stateDirectory
        item.menu = menu
        // 0.5초마다 상태 파일을 다시 본다. 녹음 중에는 이 주기가 곧 깜빡이는 속도다.
        timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in self?.refresh() }
        // 메뉴가 열려 있는 동안에도 깜빡임이 멈추지 않게 한다.
        RunLoop.main.add(timer!, forMode: .common)
        refresh()
    }

    private func show(symbol: String, tint: NSColor?, alpha: CGFloat = 1, description: String) {
        guard let button = item.button,
              let symbolImage = NSImage(systemSymbolName: symbol, accessibilityDescription: description) else { return }
        if let tint = tint {
            // 색이 있는 상태(녹음 중 빨강 등)는 직접 칠한 그림을 쓴다.
            // 템플릿 그림에 contentTintColor 를 주는 방식은 메뉴 막대에서 색이 먹지 않고 검게 나온다(실측).
            button.image = Self.tinted(symbolImage, with: tint)
        } else {
            symbolImage.isTemplate = true  // 템플릿이면 밝은/어두운 메뉴 막대에 맞춰 색이 자동으로 바뀐다
            button.image = symbolImage
        }
        button.alphaValue = alpha
        button.toolTip = description
    }

    /// 기호 그림의 모양은 그대로 두고 색만 입힌 새 그림을 만든다.
    private static func tinted(_ image: NSImage, with color: NSColor) -> NSImage {
        let result = NSImage(size: image.size, flipped: false) { rect in
            image.draw(in: rect)
            color.set()
            rect.fill(using: .sourceAtop)  // 이미 그려진 부분(기호 모양)에만 색을 덮는다
            return true
        }
        result.isTemplate = false
        return result
    }

    private func refresh() {
        switch MeetingPhase.read(from: stateDirectory) {
        case .idle:
            show(symbol: "record.circle", tint: nil, description: "회의 녹음: 대기 중")
        case .recording:
            blinkOn.toggle()
            show(symbol: "record.circle.fill", tint: .systemRed, alpha: blinkOn ? 1 : 0.35,
                 description: "회의 녹음: 녹음 중")
        case .processing(let step, _, _):
            show(symbol: "ellipsis.circle", tint: nil, description: "회의 녹음: \(step)")
        case .finished(let ok, let message):
            show(symbol: ok ? "checkmark.circle.fill" : "exclamationmark.triangle.fill",
                 tint: ok ? .systemGreen : .systemOrange, description: message)
        }
    }
}
