//
//  RenderHarness.swift — macOS 主机验证/截图工具（不属于 iOS App target）。
//
//  两种模式：
//    render ：用真实 bridge fixtures 驱动同一份 SwiftUI 视图，经 ImageRenderer 输出 390×844@2x PNG；
//             home 页面用真实 CPython bridge 启动并等待 53 条契约自检结果。
//    flow   ：用真实 CPython + AppModel 走完整单机流程（定缺→换三张→出牌→窗口超时→杠/胡→结算→下一局），
//             验证自动存档；另一个进程 restore 校验断点恢复。结果写 JSON 供交接报告引用。
//
//  仅 macOS 主机运行；iOS App 不包含该文件。
//
import SwiftUI
import AppKit
import Foundation

enum HarnessError: Error, CustomStringConvertible {
    case message(String)
    var description: String {
        switch self { case let .message(m): return m }
    }
}

func log(_ s: String) {
    FileHandle.standardOutput.write(Data((s + "\n").utf8))
}

@MainActor
func waitUntil(timeout: TimeInterval, _ condition: () -> Bool) -> Bool {
    let deadline = Date().addingTimeInterval(timeout)
    while !condition() && Date() < deadline {
        RunLoop.main.run(until: Date().addingTimeInterval(0.05))
    }
    return condition()
}

// MARK: - 截图外壳（模拟 iPhone 安全区；仅用于主机预览）

struct PreviewShell<Content: View>: View {
    let content: Content
    init(@ViewBuilder content: () -> Content) { self.content = content() }

    var body: some View {
        ZStack(alignment: .top) {
            BackdropView()
            VStack(spacing: 0) {
                Color.clear.frame(height: 59)
                content
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                Color.clear.frame(height: 34)
            }
            // 仅用于预览的 iOS 状态栏示意（真实 App 由系统状态栏绘制）
            HStack {
                Text("9:41")
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundStyle(.white)
                Spacer()
                HStack(spacing: 5) {
                    Text("5G")
                        .font(.system(size: 11, weight: .semibold))
                    Image(systemName: "wifi")
                        .font(.system(size: 13, weight: .semibold))
                    Image(systemName: "battery.100")
                        .font(.system(size: 15, weight: .regular))
                }
                .foregroundStyle(.white)
            }
            .padding(.horizontal, 26)
            .frame(height: 59)
        }
        .frame(width: 390, height: 844)
        .background(Color(hex: 0x0A3324))
        .environment(\.colorScheme, .dark)
    }
}

@MainActor
func snapshot<V: View>(_ view: V, model: AppModel, to url: URL) throws {
    let content = PreviewShell { view }.environmentObject(model)
    let renderer = ImageRenderer(content: content)
    renderer.scale = 2.0
    guard let cg = renderer.cgImage else {
        throw HarnessError.message("ImageRenderer 未产出图像: \(url.lastPathComponent)")
    }
    let rep = NSBitmapImageRep(cgImage: cg)
    guard let data = rep.representation(using: .png, properties: [:]) else {
        throw HarnessError.message("PNG 编码失败: \(url.lastPathComponent)")
    }
    try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
    try data.write(to: url)
    log("snapshot \(url.lastPathComponent) \(cg.width)x\(cg.height) \(data.count) bytes")
}

func loadState(_ url: URL) throws -> GameState {
    let data = try Data(contentsOf: url)
    return try JSONDecoder().decode(GameState.self, from: data)
}

// MARK: - render 模式

@MainActor
func renderMode(args: [String: String]) throws {
    let fixturesDir = URL(fileURLWithPath: args["fixtures"] ?? "ios/Fixtures", isDirectory: true)
    let outDir = URL(fileURLWithPath: args["out"] ?? "docs/ios/evidence/screenshots", isDirectory: true)
    let dataRoot = URL(fileURLWithPath: args["data-dir"] ?? "ios/Build/host-preview-data", isDirectory: true)
    try? FileManager.default.removeItem(at: dataRoot)
    try FileManager.default.createDirectory(at: dataRoot, withIntermediateDirectories: true)

    // 真实 bridge（用于首页自检状态）。使用独立的空 data 目录，不恢复存档。
    let homeData = dataRoot.appendingPathComponent("home", isDirectory: true)
    try FileManager.default.createDirectory(at: homeData, withIntermediateDirectories: true)
    let bridge = try BridgeService.makeDefault()
    let homeModel = AppModel(bridge: bridge, supportDir: homeData, skipRestore: true)
    let selftestArrived = waitUntil(timeout: 12) { homeModel.selftest != nil || homeModel.selftestError != nil }
    log("home selftest arrived=\(selftestArrived) summary=\(String(describing: homeModel.selftest)) error=\(String(describing: homeModel.selftestError))")
    try snapshot(HomeView(), model: homeModel, to: outDir.appendingPathComponent("01-home.png"))
    homeModel.goHome()

    let previewDir = dataRoot.appendingPathComponent("preview", isDirectory: true)
    try FileManager.default.createDirectory(at: previewDir, withIntermediateDirectories: true)

    func fixture(_ name: String) throws -> GameState {
        try loadState(fixturesDir.appendingPathComponent("\(name).json"))
    }
    func renderFixture(_ file: String, state name: String, settle: SettleMode = .summary,
                       selected: Int? = nil, picks: [Int] = [], kong: Bool = false) throws {
        let st = try fixture(name)
        let model = AppModel(autoCreateBridge: false, supportDir: previewDir,
                             skipRestore: true, previewState: st)
        let view = GameTableView(initialSettleMode: settle, initialSelectedIndex: selected,
                                 initialExchangePicks: picks, initialKongChooser: kong)
        try snapshot(view, model: model, to: outDir.appendingPathComponent(file))
    }

    try renderFixture("02-miss.png", state: "initial_miss")
    try renderFixture("03-exchange.png", state: "exchange_open", picks: [0, 1, 2])
    try renderFixture("04-exchange-done.png", state: "exchange_done_miss")
    try renderFixture("05-table.png", state: "discard_turn", selected: 13)
    try renderFixture("06-window.png", state: "window")
    try renderFixture("07-kong-chooser.png", state: "kongs_multi_an", kong: true)
    try renderFixture("08-kong-add.png", state: "kongs_kong_add", selected: 13)
    try renderFixture("09-ai-only.png", state: "ai_only")
    try renderFixture("10-settle-summary.png", state: "settled_liuju")
    try renderFixture("11-settle-multiwin.png", state: "settled_multi_ron")
    try renderFixture("12-settle-detail.png", state: "settled_kong_transfer", settle: .detail)
    try renderFixture("13-settle-detail-liuju.png", state: "settled_liuju", settle: .detail)
    try renderFixture("14-settle-review.png", state: "settled_liuju", settle: .tableReview)
    try renderFixture("15-settle-selfdraw.png", state: "settled_selfdraw", settle: .detail)

    // 规则说明（真实首页 model 的环境对象）
    try snapshot(RulesOverlay(isPresented: .constant(true)), model: homeModel,
                 to: outDir.appendingPathComponent("16-rules.png"))
    try snapshot(RulesOverlay(isPresented: .constant(true), initialOffset: 450), model: homeModel,
                 to: outDir.appendingPathComponent("17-rules-bottom.png"))
    log("RENDER=PASS")
}

// MARK: - flow 模式

@MainActor
func flowMode(args: [String: String]) throws {
    let dataDir = URL(fileURLWithPath: args["data-dir"] ?? "ios/Build/host-flow/data", isDirectory: true)
    try? FileManager.default.removeItem(at: dataDir)
    try FileManager.default.createDirectory(at: dataDir, withIntermediateDirectories: true)

    let bridge = try BridgeService.makeDefault()
    let summary = try bridge.selftest()
    log("selftest ok=\(summary.ok) passed=\(summary.passed) failed=\(summary.failed) bridge=\(summary.bridge?.ok == true)")
    guard summary.ok, summary.passed == 53, summary.failed == 0, summary.bridge?.ok == true else {
        throw HarnessError.message("selftest 未全过: \(summary)")
    }

    let model = AppModel(bridge: bridge, supportDir: dataDir, skipRestore: true, runSelfTest: false)
    let seed = Int(args["seed"] ?? "143") ?? 143
    model.exchangeThree = args["exchange"] == "1"
    model.level = .normal
    model.startGame(seed: seed)
    guard let s0 = model.state else { throw HarnessError.message("startGame 未产生状态") }
    let validInitial = (s0.phase == "miss" && s0.actions == ["miss"])
        || (model.exchangeThree && s0.phase == "exchange" && s0.actions == ["exchange"])
    guard validInitial, s0.contractVersion == "mobile-view/v1", s0.coreVersion == "0.7.0" else {
        throw HarnessError.message("初始状态不符: phase=\(s0.phase) actions=\(s0.actions)")
    }
    let sessionURL = dataDir.appendingPathComponent("trusted_session.json")
    guard FileManager.default.fileExists(atPath: sessionURL.path) else {
        throw HarnessError.message("开局后未写受信存档")
    }
    log("flow: created round=\(s0.round) phase=\(s0.phase) hand=\(s0.hand.count) players=\(s0.players.map(\.nick))")

    var steps = 0
    var actions: [String] = []
    var windowTimeouts = 0
    var kongs = 0
    var selfWins = 0
    var aiTicks = 0
    let selfKongEnabled = args["selfkong"] == "1"
    var simulatedNow = Date()
    var maxWall = s0.wallLeft
    var minWall = s0.wallLeft

    while let st = model.state, !st.settled {
        steps += 1
        if steps > 1200 { throw HarnessError.message("流程步数超限；最后状态 phase=\(st.phase) actions=\(st.actions)") }
        maxWall = max(maxWall, st.wallLeft)
        minWall = min(minWall, st.wallLeft)

        if st.hasHumanWindow {
            if st.responseOptions.contains("win") {
                let ok = model.send(kind: "win")
                guard ok else { throw HarnessError.message("响应胡失败: \(model.lastError ?? "?")") }
                selfWins += 1
                actions.append("window:win")
            } else if windowTimeouts == 0 {
                // 第一次响应窗口：用注入未来时间验证 UI 侧 8 秒超时自动过。
                windowTimeouts += 1
                model.tick(now: Date().addingTimeInterval(10))
                actions.append("window:timeout->pass")
                guard let after = model.state, after.hasHumanWindow == false || after.window?.left != st.window?.left || after.actions != st.actions || after.message != st.message else {
                    throw HarnessError.message("窗口超时 tick 后状态未变化")
                }
            } else {
                let ok = model.send(kind: "pass")
                guard ok else { throw HarnessError.message("窗口过失败: \(model.lastError ?? "?")") }
                actions.append("window:pass")
            }
            continue
        }
        if st.aiOnly {
            simulatedNow = simulatedNow.addingTimeInterval(1)
            model.tick(now: simulatedNow)
            aiTicks += 1
            actions.append("ai_tick")
            continue
        }
        if st.isExchangeTurn {
            let counts = st.me.suitCounts
            guard let suit = counts.enumerated().filter({ $0.element >= 3 }).min(by: {
                $0.element != $1.element ? $0.element < $1.element : $0.offset < $1.offset
            })?.offset else {
                throw HarnessError.message("换三张无可选花色 counts=\(counts)")
            }
            let tiles = st.hand.filter { $0 / 9 == suit }.prefix(3).map { $0 }
            guard tiles.count == 3 else { throw HarnessError.message("换三张牌数不足") }
            let ok = model.send(kind: "exchange", tiles: Array(tiles))
            guard ok else { throw HarnessError.message("换三张失败: \(model.lastError ?? "?")") }
            actions.append("exchange:\(tiles)")
            continue
        }
        if st.isMissTurn {
            let counts = st.me.suitCounts
            let suit = counts.enumerated().min(by: { $0.element < $1.element })?.offset ?? 0
            let ok = model.send(kind: "miss", suit: suit)
            guard ok else { throw HarnessError.message("定缺失败: \(model.lastError ?? "?")") }
            actions.append("miss:\(suit)")
            continue
        }
        if st.isOwnPlayTurn {
            if st.actions.contains("win") {
                let ok = model.send(kind: "win")
                guard ok else { throw HarnessError.message("自摸失败: \(model.lastError ?? "?")") }
                selfWins += 1
                actions.append("self_win")
                continue
            }
            if selfKongEnabled, st.canSelfKong, let k = st.kongs.first {
                let ok = model.send(kind: k.kind, tile: k.tile)
                guard ok else { throw HarnessError.message("杠失败: \(model.lastError ?? "?")") }
                kongs += 1
                actions.append("\(k.kind):\(k.tile)")
                continue
            }
            let tile = flowDiscard(st)
            let ok = model.send(kind: "discard", tile: tile)
            guard ok else { throw HarnessError.message("出牌失败: \(model.lastError ?? "?")") }
            actions.append("discard:\(tile)")
            continue
        }
        throw HarnessError.message("流程停滞: phase=\(st.phase) turn=\(st.turn) actions=\(st.actions) ai_only=\(st.aiOnly) window=\(String(describing: st.window))")
    }

    guard let fin = model.state, fin.settled, let settle = fin.settle else {
        throw HarnessError.message("流程结束但未结算")
    }
    let deltaSum = settle.delta.values.reduce(0, +)
    let totalsSum = fin.totals.reduce(0, +)
    let ledgerSum = settle.ledger.reduce(0) { $0 + $1.points }
    let rowsSum = settle.rows.reduce(0) { $0 + $1.delta }
    guard deltaSum == 0, totalsSum == 0, rowsSum == 0, settle.rows.count == 4, !settle.ledger.isEmpty else {
        throw HarnessError.message("结算不变量失败 deltaSum=\(deltaSum) totalsSum=\(totalsSum) rowsSum=\(rowsSum) ledger=\(ledgerSum)")
    }
    let logURL = dataDir.appendingPathComponent("logs/mjpilot-game.log")
    guard FileManager.default.fileExists(atPath: logURL.path) else {
        throw HarnessError.message("未写调试日志")
    }
    log("flow: settled round=\(fin.round) liuju=\(settle.liuju) totals=\(fin.totals) steps=\(steps) selfWins=\(selfWins) kongs=\(kongs) timeouts=\(windowTimeouts) aiTicks=\(aiTicks) wall=\(maxWall)->\(minWall)")

    // 下一局：累计分保留、轮庄由 bridge 决定
    model.nextRound()
    guard let s2 = model.state, s2.round == fin.round + 1, s2.settled == false, s2.totals == fin.totals else {
        throw HarnessError.message("next_round 状态不符: \(String(describing: model.state?.round)) totals=\(String(describing: model.state?.totals))")
    }
    let dealer2 = s2.dealer
    // 推进到第 2 局中段：定缺/换三张 → 至少打出一张，然后模拟进入后台自动存档。
    if s2.isExchangeTurn {
        let suit = s2.me.suitCounts.enumerated().filter { $0.element >= 3 }.max(by: { $0.element < $1.element })?.offset ?? 0
        let tiles = Array(s2.hand.filter { $0 / 9 == suit }.prefix(3))
        guard model.send(kind: "exchange", tiles: tiles) else { throw HarnessError.message("第2局换三张失败") }
    }
    if let sm = model.state, sm.isMissTurn {
        let suit = sm.me.suitCounts.enumerated().min(by: { $0.element < $1.element })?.offset ?? 0
        guard model.send(kind: "miss", suit: suit) else { throw HarnessError.message("第2局定缺失败") }
    }
    if let sp = model.state, sp.isOwnPlayTurn {
        let tile = sp.drawn >= 0 ? sp.drawn : (sp.hand.last ?? -1)
        guard model.send(kind: "discard", tile: tile) else { throw HarnessError.message("第2局出牌失败: \(model.lastError ?? "?")") }
    }
    model.applicationDidEnterBackground()
    guard let saved = model.state else { throw HarnessError.message("第2局未保存") }
    let savedSummary: [String: Any] = [
        "round": saved.round,
        "phase": saved.phase,
        "dealer": saved.dealer,
        "totals": saved.totals,
        "hand": saved.hand,
        "drawn": saved.drawn,
        "actions": saved.actions,
        "message": saved.message,
        "window": saved.window.map { ["tile": $0.tile, "from": $0.from, "left": $0.left] as [String: Any] } ?? NSNull(),
        "players": saved.players.map { ["seat": $0.seat, "nick": $0.nick, "score": $0.score] as [String: Any] },
        "savedAt": ISO8601DateFormatter().string(from: Date())
    ]
    let result: [String: Any] = [
        "ok": true,
        "selftest": ["passed": summary.passed, "failed": summary.failed, "bridge": summary.bridge?.ok == true],
        "firstRound": [
            "round": fin.round, "liuju": settle.liuju, "totals": fin.totals,
            "deltaSum": deltaSum, "ledgerSum": ledgerSum, "rows": settle.rows.count,
            "steps": steps, "selfWins": selfWins, "kongs": kongs,
            "windowTimeouts": windowTimeouts, "aiTicks": aiTicks,
            "wallMax": maxWall, "wallMin": minWall,
            "settleRows": settle.rows.map { ["seat": $0.seat, "nick": $0.nick, "delta": $0.delta, "desc": $0.desc] as [String: Any] }
        ],
        "secondRound": [
            "round": saved.round, "dealer": dealer2, "phase": saved.phase,
            "totalsPreserved": saved.totals == fin.totals,
            "savedState": savedSummary
        ],
        "actionTrace": actions,
        "sessionFileBytes": (try? Data(contentsOf: sessionURL).count) ?? 0,
        "logFile": logURL.path
    ]
    let out = URL(fileURLWithPath: args["out"] ?? "docs/ios/evidence/host-flow/flow-result.json")
    try FileManager.default.createDirectory(at: out.deletingLastPathComponent(), withIntermediateDirectories: true)
    let savedSummaryData = try JSONSerialization.data(withJSONObject: savedSummary, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
    try savedSummaryData.write(to: out.deletingLastPathComponent().appendingPathComponent("saved-state.json"))
    let json = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
    try json.write(to: out)
    log("FLOW=PASS result=\(out.path)")
}

/// 与 fixtures 的 passive 策略一致：非缺门优先；优先打缺门牌；再打孤张（张数少）、小 id。
@MainActor
func flowDiscard(_ st: GameState) -> Int {
    let full = st.hand + (st.drawn >= 0 ? [st.drawn] : [])
    let missing = st.me.missing
    var pool = full.filter { $0 / 9 != missing }
    if pool.isEmpty { pool = full }
    let missPool = full.filter { $0 / 9 == missing }
    if !missPool.isEmpty { pool = missPool }
    let counts = Dictionary(grouping: full, by: { $0 }).mapValues { $0.count }
    return pool.min(by: {
        let ca = counts[$0] ?? 0, cb = counts[$1] ?? 0
        return ca != cb ? ca < cb : $0 < $1
    }) ?? full.first ?? -1
}

// MARK: - restore 模式（全新进程，从受信存档恢复并继续）

@MainActor
func restoreMode(args: [String: String]) throws {
    let dataDir = URL(fileURLWithPath: args["data-dir"] ?? "ios/Build/host-flow/data", isDirectory: true)
    let savedURL = URL(fileURLWithPath: args["saved"] ?? "ios/Build/host-flow/saved-state.json")
    let saved = try JSONSerialization.jsonObject(with: Data(contentsOf: savedURL)) as? [String: Any] ?? [:]
    let sessionURL = dataDir.appendingPathComponent("trusted_session.json")
    guard FileManager.default.fileExists(atPath: sessionURL.path) else {
        throw HarnessError.message("受信存档不存在: \(sessionURL.path)")
    }
    let bridge = try BridgeService.makeDefault()
    let model = AppModel(bridge: bridge, supportDir: dataDir, skipRestore: false, runSelfTest: false)
    guard model.screen == .game, let st = model.state else {
        throw HarnessError.message("全新进程未自动恢复到牌桌: screen=\(model.screen)")
    }
    let savedRound = saved["round"] as? Int ?? -1
    let savedPhase = saved["phase"] as? String ?? ""
    let savedTotals = saved["totals"] as? [Int] ?? []
    let savedHand = saved["hand"] as? [Int] ?? []
    let savedDrawn = saved["drawn"] as? Int ?? -2
    let savedActions = saved["actions"] as? [String] ?? []
    guard st.round == savedRound, st.phase == savedPhase, st.totals == savedTotals,
          st.hand == savedHand, st.drawn == savedDrawn, st.actions == savedActions else {
        throw HarnessError.message("恢复状态不一致：saved round=\(savedRound) phase=\(savedPhase) totals=\(savedTotals) hand=\(savedHand) drawn=\(savedDrawn) actions=\(savedActions)；restored round=\(st.round) phase=\(st.phase) totals=\(st.totals) hand=\(st.hand) drawn=\(st.drawn) actions=\(st.actions)")
    }
    guard model.managed == false, model.store.load() != nil else {
        throw HarnessError.message("恢复后托管状态/存档文件异常")
    }
    let before = st
    model.applicationBecameActive()
    guard let afterActive = model.state, afterActive.hand == before.hand, afterActive.totals == before.totals else {
        throw HarnessError.message("前台 refresh 后状态异常")
    }
    // 继续一局：按当前阶段走一步真实动作，证明恢复后可续局。
    var continued = "none"
    if let cur = model.state {
        if cur.isMissTurn {
            let suit = cur.me.suitCounts.enumerated().min(by: { $0.element < $1.element })?.offset ?? 0
            guard model.send(kind: "miss", suit: suit) else { throw HarnessError.message("恢复后定缺失败") }
            continued = "miss:\(suit)"
        } else if cur.isOwnPlayTurn {
            let tile = cur.drawn >= 0 ? cur.drawn : (cur.hand.last ?? -1)
            guard model.send(kind: "discard", tile: tile) else { throw HarnessError.message("恢复后出牌失败") }
            continued = "discard:\(tile)"
        } else if cur.actions.contains("exchange") {
            let suit = cur.me.suitCounts.enumerated().filter { $0.element >= 3 }.max(by: { $0.element < $1.element })?.offset ?? 0
            let tiles = Array(cur.hand.filter { $0 / 9 == suit }.prefix(3))
            guard model.send(kind: "exchange", tiles: tiles) else { throw HarnessError.message("恢复后换三张失败") }
            continued = "exchange"
        }
    }
    let after = model.state
    let result: [String: Any] = [
        "ok": true,
        "restoredScreen": "game",
        "round": st.round,
        "phase": st.phase,
        "dealer": st.dealer,
        "totals": st.totals,
        "hand": st.hand,
        "drawn": st.drawn,
        "actions": st.actions,
        "matchedSaved": true,
        "continued": continued,
        "afterContinue": [
            "round": after?.round ?? 0, "phase": after?.phase ?? "", "settled": after?.settled ?? false,
            "handCount": after?.hand.count ?? 0, "actions": after?.actions ?? []
        ],
        "logFile": dataDir.appendingPathComponent("logs/mjpilot-game.log").path
    ]
    let out = URL(fileURLWithPath: args["out"] ?? "docs/ios/evidence/host-flow/restore-result.json")
    try FileManager.default.createDirectory(at: out.deletingLastPathComponent(), withIntermediateDirectories: true)
    let json = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
    try json.write(to: out)
    log("restore: round=\(st.round) phase=\(st.phase) dealer=\(st.dealer) totals=\(st.totals) hand=\(st.hand.count) drawn=\(st.drawn) actions=\(st.actions) matchedSaved=true continued=\(continued)")
    log("RESTORE=PASS result=\(out.path)")
}

// MARK: - hit 模式：验证 Canvas 设计坐标 → 命中目标（TableHitLayout）

struct HitCheck {
    var name: String
    var expected: String
    var actual: String
    var ok: Bool
}

func hitDescription(_ hit: TableHit?) -> String {
    guard let hit else { return "nil" }
    switch hit {
    case .home: return "home"
    case .manage: return "manage"
    case let .hand(index, tile): return "hand(\(index),\(tile))"
    case let .action(kind): return "action(\(kind))"
    case let .miss(suit): return "miss(\(suit))"
    case .exchangeConfirm: return "exchangeConfirm"
    case let .kong(kind, tile): return "kong(\(kind),\(tile))"
    }
}

@MainActor
func hitMode(args: [String: String]) throws {
    let fixturesDir = URL(fileURLWithPath: args["fixtures"] ?? "ios/Fixtures", isDirectory: true)
    let out = URL(fileURLWithPath: args["out"] ?? "docs/ios/evidence/host-flow/hit-result.json")
    let u: CGFloat = 390.0 / 400.0
    let dh: CGFloat = (844.0 - 59.0 - 34.0) / u
    var checks: [HitCheck] = []

    func state(_ name: String) throws -> GameState {
        try loadState(fixturesDir.appendingPathComponent("\(name).json"))
    }
    func check(_ name: String, _ st: GameState, point: CGPoint, expected: TableHit?,
               selected: Int? = nil, picks: [Int] = [], kong: Bool = false) {
        let m = TableMetrics(state: st, dh: dh, u: u)
        let hit = TableHitLayout.hit(at: point, state: st, metrics: m,
                                     selectedIndex: selected, exchangePicks: picks,
                                     kongChooser: kong)
        let exp = hitDescription(expected), act = hitDescription(hit)
        checks.append(HitCheck(name: name, expected: exp, actual: act, ok: exp == act))
    }

    // 1. 自己回合：点新摸的牌 → hand(13, drawn 12)；顶栏大厅/托管
    do {
        let st = try state("discard_turn")
        let m = TableMetrics(state: st, dh: dh, u: u)
        let rects = TableMetrics.ownHandRects(st, selected: nil)
        if let drawn = rects.first(where: { $0.index == 13 }) {
            let c = CGPoint(x: drawn.rect.midX, y: drawn.rect.midY + m.handTop)
            check("discard_turn.tap_drawn", st, point: c, expected: .hand(index: 13, tile: st.drawn))
        } else {
            checks.append(HitCheck(name: "discard_turn.tap_drawn", expected: "hand(13,\(st.drawn))", actual: "missing_rect", ok: false))
        }
        // 选中上浮 8u 后，命中区同步上移
        if let drawn = TableMetrics.ownHandRects(st, selected: 13).first(where: { $0.index == 13 }) {
            let c = CGPoint(x: drawn.rect.midX, y: drawn.rect.midY + m.handTop)
            check("discard_turn.tap_selected_drawn", st, point: c, expected: .hand(index: 13, tile: st.drawn), selected: 13)
        }
        check("header.home", st, point: CGPoint(x: 35, y: 17), expected: .home)
        check("header.manage", st, point: CGPoint(x: 359, y: 17), expected: .manage)
        check("table.blank", st, point: CGPoint(x: 310, y: 100), expected: nil)
    }

    // 2. 响应窗口：四个按钮中心
    do {
        let st = try state("window")
        let m = TableMetrics(state: st, dh: dh, u: u)
        for (kind, rect) in TableMetrics.actionRects(st.responseOptions, metrics: m) {
            let expected: TableHit = kind == "__kong__" ? .action("__kong__") : .action(kind)
            check("window.action.\(kind)", st, point: rect.center, expected: expected)
        }
        if let win = st.window, TableMetrics.ownHandRects(st, selected: nil).first != nil {
            // 窗口期间不能点手牌出牌（actions 不含 discard）。
            let hand = TableMetrics.ownHandRects(st, selected: nil)[0]
            let c = CGPoint(x: hand.rect.midX, y: hand.rect.midY + m.handTop + 8)
            check("window.hand_not_discardable", st, point: c, expected: nil)
            _ = win
        }
    }

    // 3. 定缺：三个花色框
    do {
        let st = try state("initial_miss")
        for (suit, rect) in TableMetrics.missRects(dh: dh) {
            check("miss.suit.\(suit)", st, point: rect.center, expected: .miss(suit))
        }
        let hand = TableMetrics.missHandRects(st, dh: dh)[0]
        check("miss.hand_not_tappable", st, point: hand.rect.center, expected: nil)
    }

    // 4. 换三张：选三张同花色后可确认；手牌索引可点；其他位置不误触
    do {
        let st = try state("exchange_open")
        let picks = [0, 1, 2]
        let tiles = picks.map { TableMetrics.handTileAt(st, index: $0) }
        let same = Set(tiles.map { $0 / 9 }).count == 1
        if same {
            let hand = TableMetrics.missHandRects(st, dh: dh)[1]
            check("exchange.pick_second", st, point: CGPoint(x: hand.rect.midX, y: hand.rect.midY), expected: .hand(index: 1, tile: tiles[1]), picks: picks)
            check("exchange.confirm_ready", st, point: TableMetrics.exchangeConfirmRect(dh: dh).center, expected: .exchangeConfirm, picks: picks)
            check("exchange.confirm_not_ready", st, point: TableMetrics.exchangeConfirmRect(dh: dh).center, expected: nil, picks: [0, 1])
        } else {
            checks.append(HitCheck(name: "exchange.pick_second", expected: "same_suit_picks", actual: "\(tiles)", ok: false))
        }
        check("exchange.header_blocked", st, point: CGPoint(x: 35, y: 17), expected: nil, picks: picks)
    }

    // 5. 多杠选择：两个暗杠选项
    do {
        let st = try state("kongs_multi_an")
        for (k, rect) in TableMetrics.kongRects(kongs: st.kongs, dh: dh) {
            let expected: TableHit = .kong(kind: k.kind, tile: k.tile)
            check("kong.option.\(k.tile)", st, point: rect.center, expected: expected, kong: true)
        }
        // 多杠面板打开时点手牌不穿透。
        if let hand = TableMetrics.ownHandRects(st, selected: nil).last {
            check("kong.panel_blocks_hand", st, point: CGPoint(x: hand.rect.midX, y: hand.rect.midY + TableMetrics(state: st, dh: dh, u: u).handTop + 8), expected: nil, kong: true)
        }
    }

    // 6. 已胡后 ai_only：不能点手牌/托管仍在顶栏但不触发出牌
    do {
        let st = try state("ai_only")
        let m = TableMetrics(state: st, dh: dh, u: u)
        if let hand = TableMetrics.ownHandRects(st, selected: nil).first {
            check("ai_only.hand_not_tappable", st, point: CGPoint(x: hand.rect.midX, y: hand.rect.midY + m.handTop + 8), expected: nil)
        }
        check("ai_only.manage_disabled", st, point: CGPoint(x: 359, y: 17), expected: nil)
    }

    let passed = checks.filter { $0.ok }.count
    let failed = checks.count - passed
    let result: [String: Any] = [
        "ok": failed == 0,
        "passed": passed,
        "failed": failed,
        "total": checks.count,
        "u": Double(u),
        "dh": Double(dh),
        "checks": checks.map { ["name": $0.name, "expected": $0.expected, "actual": $0.actual, "ok": $0.ok] as [String: Any] }
    ]
    try FileManager.default.createDirectory(at: out.deletingLastPathComponent(), withIntermediateDirectories: true)
    let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
    try data.write(to: out)
    for c in checks where !c.ok {
        log("HIT FAIL \(c.name) expected=\(c.expected) actual=\(c.actual)")
    }
    log("hit: passed=\(passed) failed=\(failed) total=\(checks.count)")
    if failed > 0 { throw HarnessError.message("命中测试失败 \(failed) 项") }
    log("HIT=PASS result=\(out.path)")
}

// MARK: - 入口

@main
struct MJPilotPreviewHarness {
    @MainActor
    static func main() {
        let raw = Array(CommandLine.arguments.dropFirst())
        guard let mode = raw.first else {
            log("usage: MJPilotPreviewHarness <render|flow|restore> [--key value ...]")
            exit(2)
        }
        var args: [String: String] = [:]
        var i = 1
        while i + 1 < raw.count {
            if raw[i].hasPrefix("--") {
                args[String(raw[i].dropFirst(2))] = raw[i + 1]
                i += 2
            } else {
                i += 1
            }
        }
        do {
            switch mode {
            case "render": try renderMode(args: args)
            case "flow": try flowMode(args: args)
            case "restore": try restoreMode(args: args)
            case "hit": try hitMode(args: args)
            default: throw HarnessError.message("未知模式: \(mode)")
            }
            exit(0)
        } catch {
            FileHandle.standardError.write(Data("HARNESS_FAIL: \(error)\n".utf8))
            exit(1)
        }
    }
}
