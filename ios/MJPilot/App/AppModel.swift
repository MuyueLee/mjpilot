//
//  AppModel.swift — iOS 界面的状态与用例编排。
//
//  本文件不实现规则/AI：它只负责调用 BridgeService（内嵌 CPython → mjpilot.bridge），
//  维护页面切换、自动推进计时、响应窗口倒计时、沙盒自动存档与生命周期。
//
import Foundation
import SwiftUI

enum Difficulty: String, CaseIterable, Codable {
    case easy, normal, hard
    var cn: String {
        switch self {
        case .easy: return "简单"
        case .normal: return "普通"
        case .hard: return "困难"
        }
    }
    var next: Difficulty {
        switch self {
        case .easy: return .normal
        case .normal: return .hard
        case .hard: return .easy
        }
    }
}

enum AppScreen: Equatable {
    case home
    case game
    case onlineLobby
}

enum SettleMode: Equatable {
    case summary
    case detail
    case tableReview
}

/// 胡牌播报（设计 22）：只承载页面事件与文案，不改变任何游戏状态。
struct WinNotice: Identifiable, Equatable {
    let id = UUID()
    var names: [String]
    let tile: Int
    let from: Int
    let selfdraw: Bool
    let fromName: String

    var namesText: String { names.joined(separator: "、") }
    var tag: String { selfdraw ? "自摸" : "点炮" }
    var title: String {
        let t = TileNaming.name(tile)
        return "\(namesText) " + (selfdraw ? "自摸" : "点炮胡") + " \(t)"
    }
    var subtitle: String {
        var s = selfdraw ? "点击继续" : "\(fromName) 放炮"
        if !selfdraw && names.count > 1 {
            let sound = names.count == 2 ? "一炮双响"
                : (names.count == 3 ? "一炮三响" : "一炮多响")
            s += " · \(sound)"
        }
        return s + " · 点击继续"
    }
    var speech: String {
        var s = namesText + (selfdraw ? "自摸" : "点炮胡") + TileNaming.name(tile)
        if !selfdraw {
            s += "，" + fromName + "放炮"
            if names.count > 1 {
                let sound = names.count == 2 ? "一炮双响"
                    : (names.count == 3 ? "一炮三响" : "一炮多响")
                s += "，" + sound
            }
        }
        return s
    }
}

final class AppModel: ObservableObject {
    // MARK: - 发布状态

    @Published var screen: AppScreen = .home
    @Published var state: GameState?
    @Published var level: Difficulty = .normal
    @Published var exchangeThree: Bool = false
    @Published var allowPingHu: Bool = false
    // MARK: 联网对战
    @Published var online: OnlineSnapshot?
    @Published var onlineMode: Bool = false
    @Published var onlineNick: String = "玩家"
    @Published var managed: Bool = false
    @Published var busy: Bool = false
    @Published var busyText: String?
    @Published var toast: String?
    @Published var startupError: String?
    @Published var startupNotice: String?
    @Published var selftest: SelfTestSummary?
    @Published var selftestError: String?
    @Published var runtimeReady: Bool = false
    @Published var showExitConfirm: Bool = false
    @Published var windowRemaining: Double?
    @Published var lastError: String?
    /// 当前展示的胡牌确认条；非 nil 时牌桌输入与本地 AI 计时均冻结。
    @Published var winNotice: WinNotice?
    /// 自摸按钮的轻微呼吸动效节拍（每 140ms 递增）。
    @Published var pulseTick: Int = 0

    // MARK: - 私有

    let bridge: BridgeService?
    let supportDir: URL
    let store: SessionStore
    let log: GameLog

    private var timer: Timer?
    private let onlineWork = DispatchQueue(label: "com.mjpilot.online", qos: .userInitiated)
    private var onlinePollAt = Date.distantPast
    private var lastOnlineStage = ""
    private var windowDeadline: Date?
    private var lastAutoStep: Date = .distantPast
    private var lastAIStep: Date = .distantPast
    private var toastToken: UUID = UUID()
    private var autoSaveFailureReported = false

    // 胡牌播报队列：首次加载/重连只建基线；同 round 内 won 由 false→true 才算新事件。
    private var winNoticeQueue: [WinNotice] = []
    private var winNoticeDeadline: Date?
    private var winSeen = [Bool](repeating: false, count: 4)
    private var winTrackingRound: Int = -1
    private var lastPulse: Date = .distantPast
    private let winBlockDuration: TimeInterval = 5

    // MARK: - 初始化

    /// - Parameters:
    ///   - bridge: 注入已初始化的嵌入服务（测试/预览复用）；nil 且 autoCreateBridge=true 时自动创建。
    ///   - autoCreateBridge: 是否尝试启动 CPython；纯截图预览可传 false。
    ///   - supportDir: 覆盖 Application Support 目录（测试用临时目录）。
    ///   - skipRestore: 跳过启动时自动恢复（测试开新局用）。
    ///   - previewState: 直接展示一个真实 bridge 状态（截图/设计校验用，不启动 Python）。
    ///   - runSelfTest: 是否在启动时跑 53 条契约向量。
    init(bridge: BridgeService? = nil,
         autoCreateBridge: Bool = true,
         supportDir: URL? = nil,
         skipRestore: Bool = false,
         previewState: GameState? = nil,
         runSelfTest: Bool = true) {
        let dir = supportDir ?? AppEnvironment.supportDirectory()
        _ = AppEnvironment.ensureDirectory(dir)
        let store = SessionStore(dir: dir)
        #if DEBUG
        // 仅 Debug/XCUITest：每个场景从干净的首页/偏好开始（正式包忽略）。
        // 必须在本轮 GameLog 创建之前清理 logs/，否则日志目录被删后不会再创建。
        if ProcessInfo.processInfo.environment["MJPILOT_UI_RESET"] == "1", previewState == nil {
            store.clear()
            Preferences.resetForUITests()
            try? FileManager.default.removeItem(at: dir.appendingPathComponent("evidence", isDirectory: true))
            try? FileManager.default.removeItem(at: dir.appendingPathComponent("logs", isDirectory: true))
        }
        #endif
        self.supportDir = dir
        self.store = store
        self.log = GameLog(directory: dir.appendingPathComponent("logs", isDirectory: true))
        self.level = Preferences.level
        self.exchangeThree = Preferences.exchangeThree
        self.allowPingHu = Preferences.allowPingHu

        if previewState != nil {
            self.bridge = nil
            self.state = previewState
            self.screen = .game
            if let tiles = AppEnvironment.tilesDirectory() { TileStore.shared.configure(directory: tiles) }
            if let previewState { observeWins(previewState, baselineOnly: true) }
            return
        }

        var resolvedBridge = bridge
        var bootError: String?
        if resolvedBridge == nil && autoCreateBridge {
            do {
                resolvedBridge = try BridgeService.makeDefault()
            } catch {
                bootError = friendlyErrorMessage(error)
            }
        }
        self.bridge = resolvedBridge
        self.runtimeReady = resolvedBridge != nil
        self.startupError = bootError
        if let tiles = AppEnvironment.tilesDirectory() { TileStore.shared.configure(directory: tiles) }
        if let bootError {
            log.log("ERROR", "bridge init: \(bootError)")
        }

        guard let b = self.bridge else { return }
        self.log.log("APP_START", "version=\(AppInfo.version) core=\(AppInfo.coreVersion) level=\(self.level.rawValue) exchange=\(self.exchangeThree)")

        if runSelfTest { runSelfTestAndRecord(b) }
        if !skipRestore { restoreSavedSession(b) }
        startTimer()
    }

    deinit {
        timer?.invalidate()
    }

    // MARK: - 启动自检

    private func runSelfTestAndRecord(_ b: BridgeService) {
        // selftest 需要实际执行 53 条向量 + bridge smoke，放到后台队列避免阻塞首帧。
        // bridge 的 C 层对每次调用加互斥锁；selftest 只读核心，不触碰当前牌桌。
        let info = b.runtimeInfo()
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            var summary: SelfTestSummary?
            var errorText: String?
            do {
                summary = try b.selftest()
            } catch {
                errorText = friendlyErrorMessage(error)
            }
            DispatchQueue.main.async {
                guard let self else { return }
                if let info { self.writeEvidence(name: "runtime-info.json", object: info) }
                if let summary {
                    self.selftest = summary
                    if let data = try? JSONEncoder().encode(summary),
                       let obj = try? JSONSerialization.jsonObject(with: data) {
                        self.writeEvidence(name: "selftest.json", object: obj)
                    }
                    self.log.log("SELFTEST", "ok=\(summary.ok) passed=\(summary.passed) failed=\(summary.failed) bridge=\(summary.bridge?.ok == true ? "ok" : "fail")")
                    if !summary.ok {
                        self.selftestError = "契约自检失败：passed=\(summary.passed) failed=\(summary.failed)"
                    }
                } else {
                    let msg = errorText ?? "自检失败"
                    self.selftestError = msg
                    self.log.log("ERROR", "selftest: \(msg)")
                }
            }
        }
    }

    private func writeEvidence(name: String, object: Any) {
        let dir = AppEnvironment.evidenceDirectory(supportDir: supportDir)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        if JSONSerialization.isValidJSONObject(object),
           let data = try? JSONSerialization.data(withJSONObject: object, options: [.prettyPrinted, .sortedKeys]),
           let text = String(data: data, encoding: .utf8) {
            try? text.write(to: dir.appendingPathComponent(name), atomically: true, encoding: .utf8)
        }
    }

    private func restoreSavedSession(_ b: BridgeService) {
        guard let raw = store.load() else { return }
        do {
            let restored = try b.loadSession(raw: raw)
            self.state = restored
            self.screen = .game
            self.managed = false
            self.resetWinTracking()
            self.observeWins(restored, baselineOnly: true)
            self.resetWindow(from: restored)
            self.log.log("RESTORE", "round=\(restored.round) phase=\(restored.phase) settled=\(restored.settled) totals=\(restored.totals)")
        } catch {
            let msg = friendlyErrorMessage(error)
            self.log.log("ERROR", "restore: \(msg)")
            self.store.clear()
            self.startupNotice = "上局存档无法恢复，已返回大厅"
        }
    }

    private func startTimer() {
        timer?.invalidate()
        let t = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in
            // 不用 Task/@MainActor：iOS 14 没有系统自带的 Swift 并发运行库，
            // 直接用主队列，避免链接 @rpath/libswift_Concurrency.dylib。
            DispatchQueue.main.async { self?.tick() }
        }
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    // MARK: - 计时驱动（托管 / ai_only / 响应超时）

    /// 由 0.1s 定时器调用；也可由主机测试注入时间调用。
    func tick(now: Date = Date()) {
        if let deadline = winNoticeDeadline, now >= deadline {
            advanceWinNotice(now)
        }
        if let st = state, screen == .game, !st.settled, st.canSelfWin,
           now.timeIntervalSince(lastPulse) >= 0.14 {
            lastPulse = now
            pulseTick &+= 1
        }
        if onlineMode || screen == .onlineLobby {
            if screen == .game, let st = state, !st.settled {
                windowRemaining = st.window.map { max(0, Double($0.left)) }
            }
            if !busy, now.timeIntervalSince(onlinePollAt) >= 0.35 {
                onlinePollAt = now
                pollOnline()
            }
            return
        }
        guard let b = bridge, screen == .game, let st = state, !st.settled else { return }

        if let win = st.window {
            let remaining = windowDeadline.map { max(0, $0.timeIntervalSince(now)) } ?? Double(win.left)
            windowRemaining = remaining
            if showExitConfirm { return }
            if managed {
                if winNotice == nil, now.timeIntervalSince(lastAutoStep) >= 0.42 {
                    lastAutoStep = now
                    autoStep(b)
                }
            } else if remaining <= 0, st.actions.contains("pass"), !busy {
                // bridge 自身不会超时推进（只有联网服务端调用 expire_window）；
                // 单机响应窗口必须由 UI 在倒计时归零时发 pass。
                windowDeadline = nil
                windowRemaining = 0
                log.log("WINDOW_TIMEOUT", "remaining<=0 -> auto pass")
                send(kind: "pass", b: b)
            }
            return
        }

        windowRemaining = nil
        if showExitConfirm { return }

        if st.aiOnly {
            // 人类已胡：由 ai_step 逐张推进其余玩家（约 2 倍速），每次只到一个可见事件。
            if winNotice == nil, now.timeIntervalSince(lastAIStep) >= 0.2 {
                lastAIStep = now
                aiStep(b)
            }
            return
        }

        if managed {
            // 托管：auto_step 由内置代理替人类行动；节奏与 Android 一致约 420ms。
            if winNotice == nil, now.timeIntervalSince(lastAutoStep) >= 0.42 {
                lastAutoStep = now
                autoStep(b)
            }
        }
    }

    // MARK: - 联网对战

    /// 首页进入联网大厅。连接、建房、加房都由大厅页显式触发。
    func openOnline() {
        guard bridge != nil else {
            showToast(startupError ?? "Python 核心未就绪")
            return
        }
        onlineMode = false
        screen = .onlineLobby
        lastOnlineStage = ""
        busy = false
        busyText = nil
    }

    /// 后台队列调用联网桥；Python 侧自己维护 asyncio 事件循环与心跳。
    private func runOnline(_ action: String, args: [Any] = []) {
        guard let b = bridge, !busy else { return }
        busy = true
        busyText = nil
        onlineWork.async { [weak self] in
            let result = Result { try b.onlineCall(action, args: args) }
            DispatchQueue.main.async {
                guard let self else { return }
                self.busy = false
                self.busyText = nil
                switch result {
                case let .success(snap):
                    self.handleOnline(snap)
                case let .failure(error):
                    let msg = friendlyErrorMessage(error)
                    self.lastError = msg
                    self.log.log("ERROR", "online \(action): \(msg)")
                    self.showToast(msg)
                    if let latest = try? b.onlineCall("state") {
                        self.handleOnline(latest)
                    }
                }
            }
        }
    }

    private func pollOnline() {
        guard let b = bridge, !busy else { return }
        if let snap = try? b.onlineCall("state") {
            handleOnline(snap)
        }
    }

    private func handleOnline(_ snap: OnlineSnapshot) {
        online = snap
        if snap.connected == false, onlineMode {
            onlineMode = false
            screen = .onlineLobby
            state = snap.table ?? state
            managed = false
            resetWinTracking()
            showToast(snap.error.isEmpty ? "连接已断开" : snap.error)
            lastOnlineStage = "error"
            return
        }
        guard snap.connected else {
            lastOnlineStage = snap.stage
            return
        }
        if snap.stage == "playing" || snap.stage == "settled",
           let table = snap.table {
            let entering = !onlineMode && screen == .onlineLobby
                && lastOnlineStage != "playing" && lastOnlineStage != "settled"
            if entering {
                onlineMode = true
                screen = .game
                managed = false
                showExitConfirm = false
                winNotice = nil
                resetWinTracking()
            }
            if onlineMode {
                state = table
                observeWins(table, baselineOnly: false)
                resetWindow(from: table)
                if table.settled {
                    windowRemaining = nil
                }
            }
        } else if snap.stage == "lobby" || snap.stage == "room" || snap.stage == "waiting" {
            onlineMode = false
            if screen == .onlineLobby { state = nil }
        }
        lastOnlineStage = snap.stage
    }

    func onlineConnect(host: String, port: String, nick: String) {
        let h = host.trimmingCharacters(in: .whitespacesAndNewlines)
        let n = nick.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !h.isEmpty, let p = Int(port.trimmingCharacters(in: .whitespacesAndNewlines)),
              (1...65535).contains(p), !n.isEmpty else {
            showToast("地址、端口和昵称都要填")
            return
        }
        onlineNick = n
        log.log("ONLINE_CONNECT", "host=\(h) port=\(p) nick=\(n)")
        runOnline("connect", args: [h, p, n, true])
    }

    func onlineCreate() {
        guard let snap = online, snap.connected else { return }
        runOnline("create", args: [exchangeThree, allowPingHu])
    }

    func onlineJoin(_ room: String) {
        let code = room.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
        guard code.count == 4 else {
            showToast("房间号是 4 位字母数字")
            return
        }
        runOnline("join", args: [code])
    }

    func onlineReady() { runOnline("ready") }
    func onlineStart() { runOnline("start") }
    func onlineRooms() { runOnline("rooms") }
    func onlineLeave() { runOnline("leave") }
    func onlineAgain() { runOnline("again") }

    func onlineDisconnect() {
        onlineMode = false
        state = nil
        screen = .onlineLobby
        showExitConfirm = false
        winNotice = nil
        resetWinTracking()
        runOnline("close")
    }

    func closeOnlineAndHome() {
        if online?.connected == true { runOnline("close") }
        onlineMode = false
        screen = .home
        state = nil
        managed = false
        showExitConfirm = false
        winNotice = nil
        resetWinTracking()
        lastOnlineStage = ""
    }

    // MARK: - 用户动作

    func startGame(seed: Int = -1) {
        guard let b = bridge else {
            showToast(startupError ?? "Python 核心未就绪")
            return
        }
        guard !busy else { return }
        var useSeed = seed
        #if DEBUG
        // 仅 Debug 构建：供 XCUITest 固定 seed 复现窗口/自摸/ai_only 等场景（正式包永远随机）。
        if useSeed < 0, let raw = ProcessInfo.processInfo.environment["MJPILOT_UI_SEED"], let s = Int(raw), s >= 0 {
            useSeed = s
        }
        #endif
        busy = true
        busyText = "正在发牌…"
        defer { busy = false; busyText = nil }
        log.log("START_GAME", "level=\(level.rawValue) exchange=\(exchangeThree) pinghu=\(allowPingHu) seed=\(useSeed)")
        do {
            let st = try b.createTable(level: level.rawValue, seed: useSeed,
                                       exchangeThree: exchangeThree,
                                       allowPingHu: allowPingHu)
            onlineMode = false
            managed = false
            screen = .game
            showExitConfirm = false
            lastAutoStep = Date()
            lastAIStep = .distantPast
            apply(st, b, persist: true, logSettle: true, winBaseline: true)
        } catch {
            fail("start_game", error)
        }
    }

    func nextRound() {
        if onlineMode {
            guard state?.settled == true, !busy else { return }
            log.log("ONLINE_AGAIN", "round=\(state?.round ?? 0)")
            runOnline("again")
            return
        }
        guard let b = bridge, state?.settled == true else { return }
        guard !busy else { return }
        busy = true
        busyText = "正在洗牌…"
        defer { busy = false; busyText = nil }
        log.log("NEXT_ROUND", "from_round=\(state?.round ?? 0)")
        do {
            let st = try b.nextRound()
            managed = false
            lastAutoStep = Date()
            lastAIStep = .distantPast
            apply(st, b, persist: true, logSettle: true, winBaseline: true)
        } catch {
            fail("next_round", error)
        }
    }

    /// 统一的动作入口：kind/tile/suit/tiles 与 mjpilot.bridge.act 完全一致。
    /// UI 只会从当前 state.actions / kongs[] / 手牌槽位派发合法动作；校验仍由 bridge/core 负责。
    @discardableResult
    func send(kind: String, tile: Int = -1, suit: Int = -1, tiles: [Int] = [], b: BridgeService? = nil) -> Bool {
        if onlineMode {
            guard bridge != nil, state != nil, !busy else { return false }
            let csv = tiles.map(String.init).joined(separator: ",")
            log.log("ONLINE_ACTION", "name=\(kind) tile=\(tile) suit=\(suit)")
            runOnline("act", args: [kind, tile, suit, csv])
            return true
        }
        let svc = b ?? bridge
        guard let svc else { return false }
        guard !busy else { return false }
        busy = true
        busyText = nil
        defer { busy = false; busyText = nil }
        let csv = tiles.map(String.init).joined(separator: ",")
        log.log("ACTION", "name=\(kind) tile=\(tile) suit=\(suit) tiles=\(tiles.count)")
        do {
            let st = try svc.act(kind: kind, tile: tile, suit: suit, tiles: csv)
            lastAutoStep = Date()
            apply(st, svc, persist: true, logSettle: true)
            return true
        } catch {
            fail("act \(kind)", error)
            // 出错后从 bridge 重新同步，避免界面停留在过期状态。
            if let latest = try? svc.state() {
                apply(latest, svc, persist: false, logSettle: false)
            }
            return false
        }
    }

    private func autoStep(_ b: BridgeService) {
        guard !busy else { return }
        do {
            let st = try b.autoStep()
            log.log("AUTO_STEP", "round=\(st.round) phase=\(st.phase) turn=\(st.turn)")
            apply(st, b, persist: true, logSettle: true)
        } catch {
            managed = false
            fail("auto_step", error)
        }
    }

    private func aiStep(_ b: BridgeService) {
        guard !busy else { return }
        do {
            let st = try b.aiStep()
            log.log("AI_STEP", "round=\(st.round) wall=\(st.wallLeft) settled=\(st.settled)")
            apply(st, b, persist: true, logSettle: true)
        } catch {
            fail("ai_step", error)
        }
    }

    private func apply(_ st: GameState, _ b: BridgeService, persist: Bool, logSettle: Bool,
                       winBaseline: Bool = false) {
        let wasSettled = state?.settled ?? false
        let wasAIOnly = state?.aiOnly ?? false
        let hadWindow = state?.window != nil
        state = st
        observeWins(st, baselineOnly: winBaseline)
        resetWindow(from: st)
        if let win = st.window, !hadWindow {
            log.log("WINDOW_OPEN", "round=\(st.round) left=\(win.left) actions=\(st.actions.joined(separator: ","))")
        }
        if st.aiOnly && !wasAIOnly {
            log.log("AI_ONLY", "round=\(st.round) wall=\(st.wallLeft)")
        }
        if st.settled {
            managed = false
            windowDeadline = nil
            windowRemaining = nil
            if logSettle && !wasSettled {
                let totals = st.settle?.totals ?? st.totals
                log.log("SETTLED", "round=\(st.round) liuju=\(st.settle?.liuju == true) totals=\(totals)")
            }
        }
        if persist { persistSession(b) }
        // 进入 ai_only 时允许尽快推进一步，之后保持 200ms 节奏。
        if st.aiOnly && !wasAIOnly { lastAIStep = .distantPast }
    }

    private func resetWindow(from st: GameState) {
        if let win = st.window {
            windowDeadline = Date().addingTimeInterval(Double(win.left))
            windowRemaining = Double(win.left)
        } else {
            windowDeadline = nil
            windowRemaining = nil
        }
    }

    private func persistSession(_ b: BridgeService) {
        do {
            let raw = try b.saveSession()
            if !store.save(raw) {
                autoSaveFailureReported = true
                log.log("ERROR", "autosave: write failed")
                showToast("自动存档写入失败")
            } else {
                autoSaveFailureReported = false
            }
        } catch {
            log.log("ERROR", "autosave: \(friendlyErrorMessage(error))")
            showToast("自动存档失败：\(friendlyErrorMessage(error))")
        }
    }

    // MARK: - 偏好 / 托管 / 退场

    func cycleLevel() {
        level = level.next
        Preferences.level = level
        log.log("PICK_LEVEL", level.rawValue)
    }

    func toggleExchangeThree() {
        exchangeThree.toggle()
        Preferences.exchangeThree = exchangeThree
        log.log("TOGGLE_EXCHANGE", "on=\(exchangeThree)")
    }

    func toggleAllowPingHu() {
        allowPingHu.toggle()
        Preferences.allowPingHu = allowPingHu
        log.log("TOGGLE_PINGHU", "on=\(allowPingHu)")
    }

    func toggleManaged() {
        if onlineMode {
            showToast("联网对战由服务端托管：断线 15 秒后自动接管")
            return
        }
        guard winNotice == nil else { return }
        guard screen == .game, let st = state, !st.settled else { return }
        guard !st.aiOnly else {
            showToast("你已胡牌，其他玩家由系统自动推进")
            return
        }
        managed.toggle()
        lastAutoStep = .distantPast
        lastAIStep = .distantPast
        log.log("MANAGED", "on=\(managed)")
    }

    func requestReturnHome() {
        guard winNotice == nil else { return }
        guard screen == .game else { return }
        if let st = state, !st.settled {
            showExitConfirm = true
        } else {
            goHome()
        }
    }

    func cancelReturnHome() {
        showExitConfirm = false
    }

    /// 主动返回大厅：清掉当前受信存档（与 Android「当前牌局不会保留」一致）。
    /// 系统杀进程不会调用这里，受信存档会自动恢复。
    func goHome() {
        if onlineMode {
            lastOnlineStage = "playing"
            onlineMode = false
            screen = .onlineLobby
            showExitConfirm = false
            winNotice = nil
            state = nil
            managed = false
            windowDeadline = nil
            windowRemaining = nil
            resetWinTracking()
            busy = false
            busyText = nil
            runOnline("leave")
            log.log("ONLINE_LEAVE")
            return
        }
        showExitConfirm = false
        if screen == .game {
            log.log("EXIT_GAME", "round=\(state?.round ?? 0) settled=\(state?.settled == true)")
        }
        store.clear()
        state = nil
        screen = .home
        managed = false
        windowDeadline = nil
        windowRemaining = nil
        resetWinTracking()
        busy = false
        busyText = nil
    }

    // MARK: - 生命周期

    /// 回到前台：从 bridge 重新取一次状态（含窗口剩余秒数），并同步倒计时。
    func applicationBecameActive() {
        if screen == .onlineLobby || onlineMode {
            pollOnline()
            return
        }
        guard let b = bridge, screen == .game, state != nil else { return }
        do {
            let st = try b.state()
            state = st
            observeWins(st, baselineOnly: true)
            resetWindow(from: st)
            if st.settled { managed = false }
            log.log("APP_ACTIVE", "round=\(st.round) phase=\(st.phase) settled=\(st.settled)")
        } catch {
            log.log("ERROR", "foreground refresh: \(friendlyErrorMessage(error))")
        }
    }

    /// 进入后台：立即保存完整会话，确保进程被系统回收后可恢复。
    func applicationDidEnterBackground() {
        if onlineMode || screen == .onlineLobby { return }
        guard let b = bridge, screen == .game, state != nil else { return }
        persistSession(b)
        log.log("APP_BACKGROUND", "round=\(state?.round ?? 0) settled=\(state?.settled == true)")
    }

    // MARK: - 提示

    func showToast(_ text: String) {
        let token = UUID()
        toastToken = token
        toast = text
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.4) { [weak self] in
            guard let self, self.toastToken == token else { return }
            self.toast = nil
        }
    }

    private func fail(_ context: String, _ error: Error) {
        let msg = friendlyErrorMessage(error)
        lastError = msg
        log.log("ERROR", "\(context): \(msg)")
        showToast(msg)
    }

    // MARK: - 胡牌播报（设计 22：静默视觉阻塞）

    /// 点击确认条提前继续；5 秒后也由 tick 自动调用同一路径。
    func acknowledgeWinNotice() {
        guard winNotice != nil else { return }
        advanceWinNotice(Date())
    }

    private func resetWinTracking() {
        winNoticeQueue.removeAll()
        winNotice = nil
        winNoticeDeadline = nil
        winSeen = [false, false, false, false]
        winTrackingRound = -1
    }

    /// 同 round 内 won false→true 视为新胡牌事件；一炮多响按 (from,tile) 合并。
    private func observeWins(_ st: GameState, baselineOnly: Bool, now: Date = Date()) {
        let firstState = winTrackingRound < 0
        let newRound = winTrackingRound != st.round
        if firstState || newRound {
            winNoticeQueue.removeAll()
            winNotice = nil
            winNoticeDeadline = nil
            winSeen = [false, false, false, false]
            winTrackingRound = st.round
        }
        var fresh: [WinNotice] = []
        for seat in 0..<4 {
            guard let p = st.player(seat) else { continue }
            guard p.won, !winSeen[seat] else { continue }
            winSeen[seat] = true
            if baselineOnly || firstState { continue }
            let selfdraw = p.winFrom < 0
            let name = st.seatLabel(seat)
            if selfdraw {
                fresh.append(WinNotice(names: [name], tile: p.winTile, from: p.winFrom,
                                       selfdraw: true, fromName: ""))
            } else if let idx = fresh.firstIndex(where: {
                !$0.selfdraw && $0.from == p.winFrom && $0.tile == p.winTile
            }) {
                fresh[idx].names.append(name)
            } else {
                fresh.append(WinNotice(names: [name], tile: p.winTile, from: p.winFrom,
                                       selfdraw: false, fromName: st.seatLabel(p.winFrom)))
            }
        }
        guard !fresh.isEmpty else { return }
        winNoticeQueue.append(contentsOf: fresh)
        for n in fresh {
            log.log("WIN_NOTICE", "round=\(st.round) seat_from=\(n.from) tile=\(n.tile) selfdraw=\(n.selfdraw) count=\(n.names.count)")
        }
        if winNotice == nil { startNextWinNotice(now) }
    }

    private func startNextWinNotice(_ now: Date) {
        guard winNotice == nil, !winNoticeQueue.isEmpty else { return }
        let next = winNoticeQueue.removeFirst()
        winNotice = next
        winNoticeDeadline = now.addingTimeInterval(winBlockDuration)
        lastAutoStep = .distantPast
        lastAIStep = .distantPast
    }

    private func advanceWinNotice(_ now: Date) {
        winNotice = nil
        winNoticeDeadline = nil
        lastAutoStep = .distantPast
        lastAIStep = .distantPast
        if !winNoticeQueue.isEmpty { startNextWinNotice(now) }
    }

    // MARK: - 预览/验证辅助（不参与正常玩法）

    /// 仅用于主机截图/设计校验：从真实 bridge JSON 装载一个状态，不调用 Python。
    func loadPreviewState(_ st: GameState, screen target: AppScreen = .game) {
        resetWinTracking()
        state = st
        screen = target
        observeWins(st, baselineOnly: true)
        windowDeadline = nil
        windowRemaining = nil
        managed = false
    }
}
