//
//  Persistence.swift — 受信会话存档、偏好与调试日志。
//
//  安全边界：完整存档含对手隐藏手牌与 AI RNG，只写 Application Support 私有文件；
//  日志只记录生命周期、动作名/牌号、错误摘要与自检计数，绝不写存档内容或对手手牌。
//
import Foundation

/// 受信会话存档：Application Support/MJPilot/trusted_session.json。
struct SessionStore {
    let dir: URL
    var sessionURL: URL { dir.appendingPathComponent("trusted_session.json") }

    @discardableResult
    func save(_ raw: String) -> Bool {
        do {
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let url = sessionURL
            try Data(raw.utf8).write(to: url, options: [.atomic])
            #if os(iOS)
            // 含隐藏手牌：设备解锁后才可读。仅 iOS 可用。
            try? FileManager.default.setAttributes(
                [.protectionKey: FileProtectionType.complete], ofItemAtPath: url.path)
            #endif
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            var mutable = url
            try? mutable.setResourceValues(values)
            return true
        } catch {
            return false
        }
    }

    func load() -> String? {
        guard let data = try? Data(contentsOf: sessionURL),
              let text = String(data: data, encoding: .utf8), !text.isEmpty else {
            return nil
        }
        return text
    }

    func clear() {
        try? FileManager.default.removeItem(at: sessionURL)
    }
}

/// 非敏感偏好（难度、换三张开关）。与受信存档分开存 UserDefaults。
enum Preferences {
    private static var defaults: UserDefaults {
        if AppEnvironment.isHostPreview {
            return UserDefaults(suiteName: "com.mjpilot.preview") ?? .standard
        }
        return .standard
    }

    static var level: Difficulty {
        get {
            let raw = defaults.string(forKey: "mjpilot.aiLevel") ?? Difficulty.normal.rawValue
            return Difficulty(rawValue: raw) ?? .normal
        }
        set { defaults.set(newValue.rawValue, forKey: "mjpilot.aiLevel") }
    }

    static var exchangeThree: Bool {
        get { defaults.bool(forKey: "mjpilot.exchangeThree") }
        set { defaults.set(newValue, forKey: "mjpilot.exchangeThree") }
    }

    /// 平胡开关：默认关闭（只能以有番牌型胡牌）。
    static var allowPingHu: Bool {
        get { defaults.bool(forKey: "mjpilot.allowPingHu") }
        set { defaults.set(newValue, forKey: "mjpilot.allowPingHu") }
    }

    /// 仅 Debug/XCUITest 使用：清除偏好，保证每个 UI 测试从默认首页开始。
    static func resetForUITests() {
        defaults.removeObject(forKey: "mjpilot.aiLevel")
        defaults.removeObject(forKey: "mjpilot.exchangeThree")
        defaults.removeObject(forKey: "mjpilot.allowPingHu")
    }
}

/// 每日覆盖日志：Application Support/MJPilot/logs/mjpilot-game.log（当日追加，跨天覆盖）。
/// 不含任何隐藏手牌/完整存档；只用于本机排障与验收。
final class GameLog {
    let directory: URL
    let fileURL: URL
    private var currentDay: String
    private var checkedExisting = false
    private let formatter: DateFormatter
    private let dayFormatter: DateFormatter

    init(directory: URL) {
        self.directory = directory
        self.fileURL = directory.appendingPathComponent("mjpilot-game.log")
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"
        self.formatter = f
        let d = DateFormatter()
        d.locale = Locale(identifier: "en_US_POSIX")
        d.dateFormat = "yyyy-MM-dd"
        self.dayFormatter = d
        self.currentDay = d.string(from: Date())
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        rotateIfNeeded()
    }

    private func rotateIfNeeded() {
        let fm = FileManager.default
        let now = Date()
        let today = dayFormatter.string(from: now)
        if checkedExisting && today == currentDay { return }
        currentDay = today
        checkedExisting = true
        if fm.fileExists(atPath: fileURL.path) {
            let mod = (try? fm.attributesOfItem(atPath: fileURL.path)[.modificationDate] as? Date) ?? nil
            let sameDay = mod.map { dayFormatter.string(from: $0) == today } ?? false
            if !sameDay {
                try? fm.removeItem(at: fileURL)
            }
        }
    }

    func log(_ tag: String, _ message: String = "") {
        let now = Date()
        if dayFormatter.string(from: now) != currentDay { rotateIfNeeded() }
        let line = "\(formatter.string(from: now)) [\(tag)] \(message)\n"
        guard let data = line.data(using: .utf8) else { return }
        if !FileManager.default.fileExists(atPath: fileURL.path) {
            try? data.write(to: fileURL, options: [.atomic])
            return
        }
        if let handle = try? FileHandle(forWritingTo: fileURL) {
            defer { try? handle.close() }
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: data)
        }
    }
}
