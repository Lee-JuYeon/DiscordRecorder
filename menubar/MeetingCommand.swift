// MeetingCommand — `meeting` 실행 파일을 부르는 얇은 통로.
//
// 이 앱은 녹음·전사·설정 읽기를 직접 하지 않는다. 전부 meeting(파이썬)에게 시키고,
// 결과는 state/ 폴더의 파일이나 표준 출력으로 받는다. 그래서 로직은 한 곳(파이썬)에만 있다.

import Foundation

struct MeetingCommand {
    let path: String

    /// 끝나기를 기다리지 않고 실행한다. (toggle 처럼 결과를 state 파일로 확인하는 명령용)
    func start(_ arguments: [String]) {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: path)
        process.arguments = arguments
        do {
            try process.run()
        } catch {
            FileHandle.standardError.write("meeting 실행 실패: \(error)\n".data(using: .utf8)!)
        }
    }

    /// 끝날 때까지 기다렸다가 표준 출력을 돌려준다. (info 처럼 금방 끝나는 조회 명령용)
    func output(_ arguments: [String]) -> Data? {
        let process = Process()
        let pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: path)
        process.arguments = arguments
        process.standardOutput = pipe
        do {
            try process.run()
        } catch {
            return nil
        }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        return process.terminationStatus == 0 ? data : nil
    }

    var rootDirectory: URL { URL(fileURLWithPath: path).deletingLastPathComponent() }
    var stateDirectory: URL { rootDirectory.appendingPathComponent("state") }  // config.py 의 STATE_DIR
}
