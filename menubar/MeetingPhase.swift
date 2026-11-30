// MeetingPhase — 지금 무엇을 하는 중인지. state 폴더의 파일 유무로 판단한다.
//
// 녹음과 전사는 다른 프로세스(meeting.py)가 하므로, 이 앱은 그쪽이 남기는 파일만 본다.
//   session.json     있으면 녹음 중           (recorder.py 가 만들고 지운다)
//   processing.json  있으면 전사·회의록 작성 중 (meeting.py 가 만들고 지운다. 단계 이름이 들어 있다)
//   result.json      마지막 작성 결과         (meeting.py 가 만든다)
//   result.seen      결과를 이미 확인했다는 표시 (이 앱이 만든다. 새 결과가 나오면 meeting.py 가 지운다)
// 파일로 주고받기 때문에 이 앱이 꺼져 있어도 녹음은 그대로 돌고, 다시 켜면 표시가 바로 맞는다.
// 파일 이름은 config.py 와 짝이다. 한쪽을 바꾸면 다른 쪽도 바꾼다.

import Foundation

enum MeetingPhase {
    case idle
    case recording(since: Date)
    case processing(step: String, index: Int, total: Int)
    /// 새 결과가 나왔고 아직 확인하지 않았다.
    case finished(ok: Bool, message: String)

    static func read(from stateDirectory: URL) -> MeetingPhase {
        let manager = FileManager.default
        func url(_ name: String) -> URL { stateDirectory.appendingPathComponent(name) }
        func json(_ name: String) -> [String: Any]? {
            guard let data = try? Data(contentsOf: url(name)) else { return nil }
            return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
        }

        if manager.fileExists(atPath: url("session.json").path) {
            let created = (try? manager.attributesOfItem(atPath: url("session.json").path)[.creationDate]) as? Date
            return .recording(since: created ?? Date())
        }
        if let processing = json("processing.json") {
            return .processing(step: processing["step"] as? String ?? "준비 중",
                               index: processing["index"] as? Int ?? 0,
                               total: processing["total"] as? Int ?? 0)
        }
        if let result = json("result.json"), !manager.fileExists(atPath: url("result.seen").path) {
            return .finished(ok: result["ok"] as? Bool ?? false, message: result["message"] as? String ?? "")
        }
        return .idle
    }

    /// 마지막으로 만들어진 회의록 파일 경로. 확인 여부와 상관없이 돌려준다.
    static func lastMinutesPath(in stateDirectory: URL) -> String? {
        guard let data = try? Data(contentsOf: stateDirectory.appendingPathComponent("result.json")),
              let result = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let path = result["path"] as? String,
              FileManager.default.fileExists(atPath: path) else { return nil }
        return path
    }

    static func markSeen(in stateDirectory: URL) {
        FileManager.default.createFile(atPath: stateDirectory.appendingPathComponent("result.seen").path, contents: nil)
    }
}
