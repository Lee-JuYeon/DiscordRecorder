// AppInfo — 메뉴에 보여 줄 현재 설정값. `meeting info` 가 내는 JSON 을 그대로 받는다.
//
// 설정을 읽고 해석하는 일(config.json, 기본값, 경로 풀기)은 config.py 한 곳에서만 한다.
// 이 앱이 config.json 을 직접 읽으면 같은 규칙을 두 번 구현하게 되므로, 결과만 받아 온다.

import Foundation

struct AppInfo: Decodable {
    let myName: String
    let micName: String
    let loopbackName: String
    let hotkey: String
    let minutesCommand: String
    let outputDir: String
    let recordingsDir: String
    let keepRecordingsDays: Int  // 0 이면 지우지 않는다
    let speakers: [String]       // 목소리 견본이 등록된 사람들. 비어 있으면 상대는 구분하지 않는다
    let configPath: String
    let missing: [String]  // 빠진 준비물. 비어 있으면 녹음할 수 있다.

    enum CodingKeys: String, CodingKey {
        case myName = "my_name", micName = "mic_name", loopbackName = "loopback_name", hotkey
        case minutesCommand = "minutes_command", outputDir = "output_dir"
        case recordingsDir = "recordings_dir", keepRecordingsDays = "keep_recordings_days"
        case configPath = "config_path", missing, speakers
    }

    static func load(using command: MeetingCommand) -> AppInfo? {
        guard let data = command.output(["info"]) else { return nil }
        return try? JSONDecoder().decode(AppInfo.self, from: data)
    }
}
