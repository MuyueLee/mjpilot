//
//  MjpilotRuntime.swift
//  mjpilot CPython 嵌入层的 Swift 包装（主工程可直接复制）。
//
//  依赖同目录的 mjpilot_embed.h / mjpilot_embed.c（C 层）与 mjpilot_embed_runtime.py（分发层）。
//  不包含任何规则/番型/计分/AI：所有算法调用都转发给 mjpilot.bridge / mjpilot.contract。
//
//  使用方式（SwiftUI/UIKit 均可）：
//      let runtime = try MjpilotRuntime(config: .forIOSBundle(tempDir: tmpURL))
//      let state = try runtime.createTable(dataDir: appSupportDir.path, level: "normal", seed: -1)
//      let next  = try runtime.autoStep()
//      let raw   = try runtime.saveSession()          // 只写沙盒文件
//      let back  = try runtime.loadSession(raw: raw)
//
//  线程：init/ shutdown 在主线程；其它方法任意线程可调（C 层按线程身份管理 GIL）。
//  mjpilot.bridge 是模块级单桌，不支持并发重入；C 层用 GIL 把调用串行化，Swift 侧
//  仍应保证“一次只发一个动作”，后台调用完再回主线程更新 UI。
//

import Foundation

public final class MjpilotRuntime {

    // MARK: - 配置

    /// 嵌入配置。iOS 用 `.forIOSBundle(...)`；macOS 主机探针/Catalyst 可显式构造。
    public struct Config {
        /// Python home：iOS = `<App.app>/python`；macOS 主机 = `.../Python.framework/Versions/3.12`。
        public var pythonHome: String
        /// 应用代码目录：iOS = `<App.app>/app`（内含 mjpilot/ 与 mjpilot_embed_runtime.py）。
        public var appDir: String
        /// 写入 sys.executable；iOS 必须是 `<App.app>/<可执行文件>`（.fwork 加载器依赖其目录）。
        public var executable: String
        /// 写入 TMPDIR（tempfile.mkdtemp 等）；iOS 传 NSTemporaryDirectory()。
        public var tempDir: String?
        /// 可选 LANG；nil 时沿用环境，没有则用 en_US.UTF-8。UTF-8 mode 始终开启。
        public var locale: String?

        public init(pythonHome: String, appDir: String, executable: String,
                    tempDir: String? = nil, locale: String? = nil) {
            self.pythonHome = pythonHome
            self.appDir = appDir
            self.executable = executable
            self.tempDir = tempDir
            self.locale = locale
        }

        /// iOS App 的标准资源布局（与 Python-Apple-support build/utils.sh 的约定一致）：
        ///   <App.app>/MjpilotGate            可执行文件（bundle.executablePath）
        ///   <App.app>/python/lib/python3.12  stdlib（解包目录）
        ///   <App.app>/python/lib/python3.12/lib-dynload/*.fwork  扩展模块占位
        ///   <App.app>/app/mjpilot            mjpilot 包 + 包内 vectors
        ///   <App.app>/app/mjpilot_embed_runtime.py
        ///   <App.app>/Frameworks/Python.framework 与 <mod>.framework
        public static func forIOSBundle(_ bundle: Bundle = .main,
                                        tempDir: URL,
                                        locale: String? = nil) -> Config {
            let bundlePath = bundle.bundlePath
            let exe = bundle.executablePath
                ?? (bundlePath as NSString).appendingPathComponent(
                    (bundle.infoDictionary?["CFBundleExecutable"] as? String) ?? "MjpilotGate")
            return Config(
                pythonHome: (bundlePath as NSString).appendingPathComponent("python"),
                appDir: (bundlePath as NSString).appendingPathComponent("app"),
                executable: exe,
                tempDir: tempDir.path,
                locale: locale ?? Locale.current.identifier.replacingOccurrences(of: "-", with: "_") + ".UTF-8"
            )
        }
    }

    // MARK: - 错误

    public enum RuntimeError: Error, LocalizedError, CustomStringConvertible {
        case notInitialized
        case python(String, traceback: String?)
        case malformedResponse(String)

        public var errorDescription: String? { description }

        public var description: String {
            switch self {
            case .notInitialized:
                return "MjpilotRuntime 尚未初始化"
            case let .python(message, traceback):
                if let tb = traceback, !tb.isEmpty {
                    return "\(message)\n\(tb)"
                }
                return message
            case let .malformedResponse(detail):
                return "无法解析嵌入层返回的 JSON：\(detail)"
            }
        }
    }

    // MARK: - 状态

    public private(set) var isInitialized = false
    private let initThread: Thread

    // MARK: - 生命周期

    /// 初始化 CPython 并导入 mjpilot。必须在主线程（或至少是长期存活的同一线程）调用。
    /// 成功后 GIL 已释放；任何线程都可以调用下面的方法。
    public init(config: Config) throws {
        self.initThread = Thread.current
        var err: UnsafeMutablePointer<CChar>? = nil
        let rc: Int32 = withOptionalCString(config.pythonHome) { home in
            withOptionalCString(config.appDir) { app in
                withOptionalCString(config.executable) { exe in
                    withOptionalCString(config.tempDir) { tmp in
                        withOptionalCString(config.locale) { loc in
                            var c = mjpilot_embed_config(python_home: home, app_dir: app,
                                                         executable: exe, temp_dir: tmp, locale: loc)
                            return mjpilot_embed_init(&c, &err)
                        }
                    }
                }
            }
        }
        if rc != 0 {
            var message = "mjpilot_embed_init 失败"
            if let e = err {
                message = String(cString: e)
                mjpilot_embed_free(e)
            }
            throw RuntimeError.python(message, traceback: nil)
        }
        self.isInitialized = true
    }

    deinit {
        if isInitialized {
            mjpilot_embed_finalize()
            isInitialized = false
        }
    }

    /// 显式结束解释器（主线程、幂等）。App 正常退出前可不调用；探针用它验证干净收尾。
    public func shutdown() {
        guard isInitialized else { return }
        mjpilot_embed_finalize()
        isInitialized = false
    }

    // MARK: - 通用 JSON 分发（mjpilot_embed_call）
    //
    // 返回的 result 已由 Python 端解码：
    //   state 类方法 → [String: Any]；selftest → [String: Any]；info → [String: Any]；
    //   version → String；save_session → String（原始受信存档，含隐藏手牌，只可写沙盒）。
    // 信封 ok=false 时抛 RuntimeError.python(error, traceback)。

    public func call(_ method: String, args: [String: Any]? = nil) throws -> Any {
        guard isInitialized else { throw RuntimeError.notInitialized }
        var argsJSON: String? = nil
        if let args = args {
            let data = try JSONSerialization.data(withJSONObject: args, options: [])
            argsJSON = String(data: data, encoding: .utf8)
        }
        let raw: UnsafeMutablePointer<CChar>? = method.withCString { m in
            if let a = argsJSON {
                return a.withCString { mjpilot_embed_call(m, $0) }
            }
            return mjpilot_embed_call(m, nil)
        }
        guard let raw = raw else {
            throw RuntimeError.python("mjpilot_embed_call 返回 NULL", traceback: nil)
        }
        defer { mjpilot_embed_free(raw) }
        let text = String(cString: raw)
        guard let data = text.data(using: .utf8),
              let env = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw RuntimeError.malformedResponse(String(text.prefix(400)))
        }
        if (env["ok"] as? Bool) == true {
            return env["result"] ?? NSNull()
        }
        let message = (env["error"] as? String) ?? "unknown error"
        let traceback = env["traceback"] as? String
        throw RuntimeError.python(message, traceback: traceback)
    }

    // MARK: - 类型化包装（直接走 C 的 mjpilot_embed_*，不经过 JSON 信封）
    //
    // 这些方法演示 Swift → C → CPython 的直接路径；SwiftUI/UIKit 日常使用二选一即可。
    // 返回值与 mjpilot.bridge 的 JSON 契约一致（state 为 mobile-view/v1）。

    public func version() throws -> String {
        try takeString(mjpilot_embed_version(), "version")
    }

    /// 运行 53 条契约向量 + bridge smoke。vectorsDir 为 nil 时使用包内 `mjpilot/vectors`。
    public func selftest(vectorsDir: String? = nil) throws -> [String: Any] {
        var raw: UnsafeMutablePointer<CChar>? = nil
        if let dir = vectorsDir {
            raw = dir.withCString { mjpilot_embed_selftest($0) }
        } else {
            raw = mjpilot_embed_selftest(nil)
        }
        return try parseObject(try takeString(raw, "selftest"), "selftest")
    }

    public func createTable(dataDir: String, level: String = "normal",
                            seed: Int = -1, exchangeThree: Bool = false,
                            noPingHu: Bool = false) throws -> [String: Any] {
        if noPingHu {
            // 用通用接口传递额外规则，兼容现有 C 接口。
            guard let state = try call("create_table", args: [
                "data_dir": dataDir, "level": level, "seed": seed,
                "exchange_three": exchangeThree, "no_ping_hu": true
            ]) as? [String: Any] else {
                throw RuntimeError.malformedResponse("create_table")
            }
            return state
        }
        let raw: UnsafeMutablePointer<CChar>? = dataDir.withCString { d in
            level.withCString { l in
                mjpilot_embed_create_table(d, l, Int32(seed), exchangeThree ? 1 : 0)
            }
        }
        return try parseObject(try takeString(raw, "create_table"), "create_table")
    }

    public func act(kind: String, tile: Int = -1, suit: Int = -1,
                    tiles: String = "") throws -> [String: Any] {
        let raw: UnsafeMutablePointer<CChar>? = kind.withCString { k in
            tiles.withCString { t in
                mjpilot_embed_act(k, Int32(tile), Int32(suit), t)
            }
        }
        return try parseObject(try takeString(raw, "act"), "act")
    }

    public func autoStep() throws -> [String: Any] {
        try parseObject(try takeString(mjpilot_embed_auto_step(), "auto_step"), "auto_step")
    }

    public func aiStep() throws -> [String: Any] {
        try parseObject(try takeString(mjpilot_embed_ai_step(), "ai_step"), "ai_step")
    }

    public func nextRound() throws -> [String: Any] {
        try parseObject(try takeString(mjpilot_embed_next_round(), "next_round"), "next_round")
    }

    public func state() throws -> [String: Any] {
        try parseObject(try takeString(mjpilot_embed_state(), "state"), "state")
    }

    /// 当前状态的原始 JSON 字符串（用于秒级比较/落盘）。
    public func stateJSON() throws -> String {
        try takeString(mjpilot_embed_state(), "state")
    }

    /// 受信完整存档（含隐藏手牌、AI RNG）：只写 App 沙盒文件，不要写日志/展示给 UI。
    public func saveSession() throws -> String {
        try takeString(mjpilot_embed_save_session(), "save_session")
    }

    public func loadSession(raw: String) throws -> [String: Any] {
        let ptr: UnsafeMutablePointer<CChar>? = raw.withCString { mjpilot_embed_load_session($0) }
        return try parseObject(try takeString(ptr, "load_session"), "load_session")
    }

    // MARK: - 私有工具

    private func takeString(_ ptr: UnsafeMutablePointer<CChar>?, _ what: String) throws -> String {
        guard let ptr = ptr else {
            let msg = String(cString: mjpilot_embed_last_error())
            throw RuntimeError.python(msg.isEmpty ? "\(what): unknown error" : msg, traceback: nil)
        }
        defer { mjpilot_embed_free(ptr) }
        return String(cString: ptr)
    }

    private func parseObject(_ json: String, _ what: String) throws -> [String: Any] {
        guard let data = json.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw RuntimeError.malformedResponse("\(what): \(json.prefix(300))")
        }
        return obj
    }
}

/// 让可选 String 在闭包内以 C 字符串（或 nil）形式存活。
@inline(__always)
private func withOptionalCString<T>(_ string: String?, _ body: (UnsafePointer<CChar>?) -> T) -> T {
    if let string = string {
        return string.withCString { body($0) }
    }
    return body(nil)
}
