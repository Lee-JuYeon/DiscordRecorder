// audioctl — 맥의 기본 오디오 장치를 읽고 바꾸는 작은 명령줄 도구.
//
// [왜 필요한가]
// 회의 녹음은 "상대 목소리"를 BlackHole(가상 장치)로도 흘려보내야 한다.
// 그러려면 회의 동안만 기본 출력을 "내 이어폰 + BlackHole" 묶음(다중 출력 기기)으로 바꾸고,
// 회의가 끝나면 원래대로 되돌려야 한다. macOS 기본 명령으로는 이걸 못 해서 CoreAudio를 직접 부른다.
//
// [전체 흐름에서의 위치]
// meeting start    → audioctl get(평소 상태 저장) → create-multi → set-output / set-input
// meeting stop     → audioctl set-output / set-input(평소 상태 복원) → destroy
//
// [명령]
//   audioctl get                          기본 입력·출력 장치를 JSON으로 출력
//   audioctl list                         모든 장치를 "UID<TAB>입력채널<TAB>출력채널<TAB>이름"으로 출력
//   audioctl set-output <UID>             기본 출력 변경
//   audioctl set-input  <UID>             기본 입력 변경
//   audioctl create-multi <이름> <UID1> <UID2>   다중 출력 기기 생성, 새 UID 출력 (UID1이 기준 시계)
//   audioctl destroy <UID>                다중 출력 기기 삭제
//
// 장치는 번호(ID)가 아니라 UID로 다룬다. 번호는 장치를 뽑았다 꽂으면 바뀌지만 UID는 안 바뀐다.
//
// 빌드: swiftc -O audioctl.swift -o bin/audioctl

import CoreAudio
import Foundation

func fail(_ message: String) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(1)
}

func address(_ selector: AudioObjectPropertySelector,
             _ scope: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal) -> AudioObjectPropertyAddress {
    AudioObjectPropertyAddress(mSelector: selector, mScope: scope, mElement: kAudioObjectPropertyElementMain)
}

let systemObject = AudioObjectID(kAudioObjectSystemObject)

func allDeviceIDs() -> [AudioDeviceID] {
    var addr = address(kAudioHardwarePropertyDevices)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(systemObject, &addr, 0, nil, &size) == noErr else { return [] }
    var ids = [AudioDeviceID](repeating: 0, count: Int(size) / MemoryLayout<AudioDeviceID>.size)
    guard AudioObjectGetPropertyData(systemObject, &addr, 0, nil, &size, &ids) == noErr else { return [] }
    return ids
}

func stringProperty(_ id: AudioDeviceID, _ selector: AudioObjectPropertySelector) -> String {
    var addr = address(selector)
    var size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
    var value: Unmanaged<CFString>?
    guard AudioObjectGetPropertyData(id, &addr, 0, nil, &size, &value) == noErr, let v = value else { return "" }
    return v.takeRetainedValue() as String
}

func uid(_ id: AudioDeviceID) -> String { stringProperty(id, kAudioDevicePropertyDeviceUID) }
func name(_ id: AudioDeviceID) -> String { stringProperty(id, kAudioObjectPropertyName) }

/// 장치의 입력 또는 출력 채널 수. 0이면 그 방향으로는 못 쓰는 장치다.
func channelCount(_ id: AudioDeviceID, _ scope: AudioObjectPropertyScope) -> Int {
    var addr = address(kAudioDevicePropertyStreamConfiguration, scope)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(id, &addr, 0, nil, &size) == noErr, size > 0 else { return 0 }
    let raw = UnsafeMutableRawPointer.allocate(byteCount: Int(size), alignment: MemoryLayout<AudioBufferList>.alignment)
    defer { raw.deallocate() }
    guard AudioObjectGetPropertyData(id, &addr, 0, nil, &size, raw) == noErr else { return 0 }
    let list = UnsafeMutableAudioBufferListPointer(raw.assumingMemoryBound(to: AudioBufferList.self))
    return list.reduce(0) { $0 + Int($1.mNumberChannels) }
}

func deviceID(forUID wanted: String) -> AudioDeviceID? {
    allDeviceIDs().first { uid($0) == wanted }
}

func defaultDevice(_ selector: AudioObjectPropertySelector) -> AudioDeviceID {
    var addr = address(selector)
    var id = AudioDeviceID(0)
    var size = UInt32(MemoryLayout<AudioDeviceID>.size)
    AudioObjectGetPropertyData(systemObject, &addr, 0, nil, &size, &id)
    return id
}

func setDefaultDevice(_ selector: AudioObjectPropertySelector, uid wanted: String) {
    guard var id = deviceID(forUID: wanted) else { fail("장치를 찾지 못함: \(wanted)") }
    var addr = address(selector)
    let status = AudioObjectSetPropertyData(systemObject, &addr, 0, nil,
                                            UInt32(MemoryLayout<AudioDeviceID>.size), &id)
    if status != noErr { fail("기본 장치 변경 실패 (\(status)): \(wanted)") }
}

func jsonString(_ s: String) -> String {
    let data = try! JSONSerialization.data(withJSONObject: [s])
    let text = String(data: data, encoding: .utf8)!
    return String(text.dropFirst().dropLast())
}

let args = Array(CommandLine.arguments.dropFirst())
guard let command = args.first else { fail("사용법: audioctl get|list|set-output|set-input|create-multi|destroy") }

switch command {
case "get":
    let input = defaultDevice(kAudioHardwarePropertyDefaultInputDevice)
    let output = defaultDevice(kAudioHardwarePropertyDefaultOutputDevice)
    print("{\"input_uid\": \(jsonString(uid(input))), \"input_name\": \(jsonString(name(input))), "
        + "\"output_uid\": \(jsonString(uid(output))), \"output_name\": \(jsonString(name(output)))}")

case "list":
    for id in allDeviceIDs() {
        let inputs = channelCount(id, kAudioObjectPropertyScopeInput)
        let outputs = channelCount(id, kAudioObjectPropertyScopeOutput)
        print("\(uid(id))\t\(inputs)\t\(outputs)\t\(name(id))")
    }

case "set-output":
    guard args.count == 2 else { fail("사용법: audioctl set-output <UID>") }
    setDefaultDevice(kAudioHardwarePropertyDefaultOutputDevice, uid: args[1])

case "set-input":
    guard args.count == 2 else { fail("사용법: audioctl set-input <UID>") }
    setDefaultDevice(kAudioHardwarePropertyDefaultInputDevice, uid: args[1])

case "create-multi":
    guard args.count == 4 else { fail("사용법: audioctl create-multi <이름> <UID1> <UID2>") }
    let newUID = "meeting-recorder-multi-\(Int(Date().timeIntervalSince1970))"
    // 기준 시계는 UID1(실제로 듣는 장치). 나머지 장치는 드리프트 보정을 켜서 소리가 어긋나지 않게 한다.
    let subDevices: [[String: Any]] = [
        [kAudioSubDeviceUIDKey: args[2]],
        [kAudioSubDeviceUIDKey: args[3], kAudioSubDeviceDriftCompensationKey: 1],
    ]
    let description: [String: Any] = [
        kAudioAggregateDeviceNameKey: args[1],
        kAudioAggregateDeviceUIDKey: newUID,
        kAudioAggregateDeviceSubDeviceListKey: subDevices,
        kAudioAggregateDeviceMainSubDeviceKey: args[2],
        // stacked = 1 이면 "통합 기기"가 아니라 같은 소리를 여러 장치로 동시에 내보내는 "다중 출력 기기"가 된다.
        kAudioAggregateDeviceIsStackedKey: 1,
        // private = 0 이어야 이 프로그램이 끝난 뒤에도 장치가 남는다.
        kAudioAggregateDeviceIsPrivateKey: 0,
    ]
    var newID = AudioDeviceID(0)
    let status = AudioHardwareCreateAggregateDevice(description as CFDictionary, &newID)
    if status != noErr { fail("다중 출력 기기 생성 실패 (\(status))") }
    print(newUID)

case "destroy":
    guard args.count == 2 else { fail("사용법: audioctl destroy <UID>") }
    guard let id = deviceID(forUID: args[1]) else { exit(0) } // 이미 없으면 할 일 없음
    let status = AudioHardwareDestroyAggregateDevice(id)
    if status != noErr { fail("다중 출력 기기 삭제 실패 (\(status))") }

default:
    fail("모르는 명령: \(command)")
}
