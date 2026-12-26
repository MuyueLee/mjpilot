//
//  BridgeService.swift — Swift 侧唯一的对局入口。
//
//  所有调用都转发到内嵌 CPython 3.12 的 mjpilot.bridge（mobile-view/v1）与
//  mjpilot.contract.selftest；本文件不实现任何规则/AI/计分。受信存档只经此落盘，
//  不进入日志或普通 UI 状态。
//
import Foundation

struct SelfTestFailure: Codable, Equatable {
    let file: String
    let error: String
}

struct BridgeSmoke: Codable, Equatable {
    let ok: Bool
    let error: String?
}

struct SelfTestSummary: Codable, Equatable {
    let ok: Bool
    let passed: Int
    let failed: Int
    let failures: [SelfTestFailure]?
    let bridge: BridgeSmoke?
    let error: String?
}

enum BridgeFailure: Error, LocalizedError {
    case runtimeUnavailable(String)
    case stateDecode(String)
    case invalidSession(String)

    var errorDescription: String? {
        switch self {
        case let .runtimeUnavailable(m): return m
        case let .stateDecode(m): return "状态解析失败：\(m)"
        case let .invalidSession(m): return "存档无效：\(m)"
        }
    }
}

/// 把 CPython / bridge 的错误压成一句用户可读的话，避免把整段 traceback 弹给玩家。
func friendlyErrorMessage(_ error: Error) -> String {
    if let e = error as? BridgeFailure { return e.errorDescription ?? "操作失败" }
    let raw = (error as? LocalizedError)?.errorDescription ?? String(describing: error)
    let first = raw.split(separator: "\n").first.map(String.init) ?? raw
    var text = first
    for prefix in ["ValueError: ", "RuntimeError: ", "TypeError: ", "AssertionError: ", "Err: "] {
        if text.hasPrefix(prefix) { text = String(text.dropFirst(prefix.count)) }
    }
    return text.isEmpty ? "操作失败" : text
}

/// C 嵌入层用 pthread 互斥锁串行化每次 Python 调用，
/// 因此允许 selftest 在后台队列运行、同时主线程做状态查询。
final class BridgeService {
    let runtime: MjpilotRuntime
    let dataDir: URL
    /// `<App.app>/app` 或预览用资源 app 目录：内含 mjpilot/ 与 mjpilot_embed_runtime.py。
    let appDir: URL

    init(runtime: MjpilotRuntime, dataDir: URL, appDir: URL) {
        self.runtime = runtime
        self.dataDir = dataDir
        self.appDir = appDir
    }

    /// 标准初始化：读取 AppEnvironment 的嵌入配置并启动 CPython。
    static func makeDefault() throws -> BridgeService {
        let support = AppEnvironment.supportDirectory()
        _ = AppEnvironment.ensureDirectory(support)
        guard let config = AppEnvironment.bridgeConfig() else {
            throw BridgeFailure.runtimeUnavailable("未找到 CPython 嵌入配置")
        }
        let runtime: MjpilotRuntime
        do {
            runtime = try MjpilotRuntime(config: config)
        } catch {
            throw BridgeFailure.runtimeUnavailable(friendlyErrorMessage(error))
        }
        let appDir = URL(fileURLWithPath: config.appDir, isDirectory: true)
        return BridgeService(runtime: runtime, dataDir: support, appDir: appDir)
    }

    /// 运行 53 条契约向量 + bridge smoke（真实 CPython 调用）。
    func selftest() throws -> SelfTestSummary {
        let vectors = appDir.appendingPathComponent("mjpilot/vectors", isDirectory: true).path
        let obj = try runtime.selftest(vectorsDir: vectors)
        let data = try JSONSerialization.data(withJSONObject: obj)
        return try JSONDecoder().decode(SelfTestSummary.self, from: data)
    }

    func runtimeInfo() -> [String: Any]? {
        (try? runtime.call("info")) as? [String: Any]
    }

    // MARK: - 状态转换

    private func decodeState(_ obj: [String: Any]) throws -> GameState {
        let data: Data
        do {
            data = try JSONSerialization.data(withJSONObject: obj)
        } catch {
            throw BridgeFailure.stateDecode(error.localizedDescription)
        }
        do {
            return try JSONDecoder().decode(GameState.self, from: data)
        } catch {
            throw BridgeFailure.stateDecode(error.localizedDescription)
        }
    }

    func createTable(level: String, seed: Int = -1, exchangeThree: Bool = false,
                     allowPingHu: Bool = false) throws -> GameState {
        let obj = try runtime.call("create_table", args: [
            "data_dir": dataDir.path, "level": level, "seed": seed,
            "exchange_three": exchangeThree, "allow_pinghu": allowPingHu,
        ])
        guard let state = obj as? [String: Any] else {
            throw BridgeFailure.stateDecode("create_table 返回类型非法")
        }
        return try decodeState(state)
    }

    func act(kind: String, tile: Int = -1, suit: Int = -1, tiles: String = "") throws -> GameState {
        let obj = try runtime.act(kind: kind, tile: tile, suit: suit, tiles: tiles)
        return try decodeState(obj)
    }

    func autoStep() throws -> GameState {
        try decodeState(try runtime.autoStep())
    }

    func aiStep() throws -> GameState {
        try decodeState(try runtime.aiStep())
    }

    func nextRound() throws -> GameState {
        try decodeState(try runtime.nextRound())
    }

    func state() throws -> GameState {
        try decodeState(try runtime.state())
    }

    // MARK: - 联网（同一套 mjpilot 协议；后台 asyncio 线程由 Python 运行时托管）

    /// 调用 `mjpilot.android_online` 的同名入口；参数按 JSON 数组透传。
    /// 联网状态里的 `table` 与 mobile-view/v1 同构，直接解码成 `GameState`。
    func onlineCall(_ action: String, args: [Any] = []) throws -> OnlineSnapshot {
        let obj = try runtime.call("online_\(action)", args: ["args": args])
        guard let dict = obj as? [String: Any] else {
            throw BridgeFailure.stateDecode("online_\(action) 返回类型非法")
        }
        let data: Data
        do {
            data = try JSONSerialization.data(withJSONObject: dict)
        } catch {
            throw BridgeFailure.stateDecode(error.localizedDescription)
        }
        do {
            return try JSONDecoder().decode(OnlineSnapshot.self, from: data)
        } catch {
            throw BridgeFailure.stateDecode(error.localizedDescription)
        }
    }

    // MARK: - 受信存档

    /// 导出完整会话（含隐藏手牌/AI RNG）。调用方只能写入沙盒文件，不得记日志或展示。
    func saveSession() throws -> String {
        try runtime.saveSession()
    }

    /// 从受信存档恢复。
    ///
    /// 存档中包含保存时的 `data_dir`/`profile_path`；App 容器路径在升级/迁移后可能变化，
    /// 因此这里只在受信侧把这两个路径重绑到当前沙盒，再交给 bridge.load_session。
    /// 其余字段（含 AI RNG、窗口、档案、累计分）原样保留，不改动任何游戏状态。
    func loadSession(raw: String) throws -> GameState {
        guard var obj = try? JSONSerialization.jsonObject(with: Data(raw.utf8)) as? [String: Any] else {
            throw BridgeFailure.invalidSession("不是有效的会话 JSON")
        }
        guard (obj["session_version"] as? Int) == 1 else {
            throw BridgeFailure.invalidSession("不支持的会话状态版本")
        }
        obj["data_dir"] = dataDir.path
        obj["profile_path"] = dataDir.appendingPathComponent("ai_profiles.json").path
        guard let rebound = try? JSONSerialization.data(withJSONObject: obj),
              let text = String(data: rebound, encoding: .utf8) else {
            throw BridgeFailure.invalidSession("无法重绑沙盒路径")
        }
        let state = try runtime.loadSession(raw: text)
        return try decodeState(state)
    }
}
