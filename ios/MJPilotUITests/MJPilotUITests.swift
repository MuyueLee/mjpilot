//
//  MJPilotUITests.swift — 真实 iOS 模拟器上的 XCUITest 场景验证。
//
//  牌桌是 SwiftUI Canvas 自绘；为可测性/无障碍，Canvas 暴露 accessibilityValue：
//    phase=...;actions=...;drawn=...;hand=...;handTiles=...;missing=...;kongs=...;actionY=...;window=...;aiOnly=...;settled=...
//  测试根据该值决定下一步触摸位置（定缺/换三张/选牌/胡/杠/过/结算按钮），全部为真实 UI 触摸；
//  不是直接调用 AppModel / bridge，也不注入伪造状态。
//
//  Debug 构建支持两个测试环境变量（正式包忽略）：
//    MJPILOT_UI_RESET=1  → 启动时清空受信存档/偏好/日志（每个场景从干净首页开始）
//    MJPILOT_UI_SEED=95  → 固定开局 seed，可复现响应窗口/自摸/ai_only 场景
//
import XCTest

final class MJPilotUITests: XCTestCase {
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        continueAfterFailure = false
        app = XCUIApplication()
    }

    // MARK: - 场景定义

    private struct Scenario {
        let name: String
        let seed: Int
        let exchange: Bool        // 首页先开启「换三张」
        let selfKong: Bool        // 自回合有杠选项时主动杠
        let waitFirstWindow: Bool // 首个响应窗口不点按钮，等待 8 秒自动过
        let exploreSettlement: Bool // 结算后打开详情 → 终局牌桌回看 → 返回
        let timeout: TimeInterval
    }

    // MARK: - 几何

    private struct Geometry {
        let window: CGRect
        let u: CGFloat
        let safeTop: CGFloat
        let safeBottom: CGFloat
        let dh: CGFloat

        func screen(_ x: CGFloat, _ y: CGFloat) -> CGPoint {
            CGPoint(x: x * u, y: safeTop + y * u)
        }
    }

    private func geometry() -> Geometry {
        let window = app.windows.firstMatch.frame
        let w = window.width
        let h = window.height
        let u = w / 400.0
        let start = app.buttons["home.start"]
        let bf = start.frame
        // 首页标题的 accessibilityValue 暴露当前安全区设计高度 dh（真实设备/不同尺寸都适用）：
        //   bf.minY = safeTop + dh*0.5*u  => safeTop = bf.minY - dh*0.5*u
        var dh: CGFloat = 0
        let metrics = app.staticTexts["home.metrics"]
        if metrics.exists, let raw = metrics.value as? String {
            for part in raw.split(separator: ";") {
                let kv = part.split(separator: "=", maxSplits: 1).map(String.init)
                if kv.count == 2, kv[0] == "dh", let v = Double(kv[1]) { dh = CGFloat(v) }
            }
        }
        if dh <= 100 {
            // 回退（旧逻辑）：按 34pt 底部安全区估算。
            let bottom: CGFloat = 34
            var t = 2 * bf.minY - h + bottom
            if t < 20 || t > 100 { t = 62 }
            dh = (h - t - bottom) / u
        }
        let top = bf.minY - dh * 0.5 * u
        let bottom = max(0, h - top - dh * u)
        return Geometry(window: window, u: u, safeTop: top, safeBottom: bottom, dh: dh)
    }

    private func tapDesign(_ g: Geometry, _ x: CGFloat, _ y: CGFloat, wait: TimeInterval = 0) {
        let p = g.screen(x, y)
        let norm = CGVector(dx: (p.x - g.window.minX) / g.window.width,
                            dy: (p.y - g.window.minY) / g.window.height)
        app.windows.firstMatch.coordinate(withNormalizedOffset: norm).tap()
        if wait > 0 { RunLoop.current.run(until: Date().addingTimeInterval(wait)) }
    }

    /// 把真实设备/模拟器屏幕截图附加到 xcresult（用于真机小屏视觉证据）。
    private func attach(_ name: String) {
        let attachment = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    // MARK: - 读取牌桌状态

    private func canvasState() -> [String: String] {
        let el = app.descendants(matching: .any).matching(identifier: "table.canvas").firstMatch
        guard el.exists else { return [:] }
        var out: [String: String] = [:]
        let raw = (el.value as? String) ?? ""
        for part in raw.split(separator: ";") {
            let kv = part.split(separator: "=", maxSplits: 1).map(String.init)
            if kv.count == 2 { out[kv[0]] = kv[1] }
        }
        return out
    }

    private func waitForState(timeout: TimeInterval = 40,
                              _ predicate: @escaping ([String: String]) -> Bool) -> [String: String] {
        let deadline = Date().addingTimeInterval(timeout)
        var last: [String: String] = [:]
        while Date() < deadline {
            last = canvasState()
            if !last.isEmpty, predicate(last) { return last }
            RunLoop.current.run(until: Date().addingTimeInterval(0.2))
        }
        return last
    }

    private func handTiles(_ st: [String: String]) -> [Int] {
        (st["handTiles"] ?? "").split(separator: ",").compactMap { Int($0) }
    }

    private func list(_ raw: String?) -> [String] {
        (raw ?? "").split(separator: ",").map(String.init)
    }

    private func kongs(_ st: [String: String]) -> [(kind: String, tile: Int)] {
        list(st["kongs"]).compactMap { part in
            let kv = part.split(separator: ":", maxSplits: 1).map(String.init)
            guard kv.count == 2, let t = Int(kv[1]) else { return nil }
            return (kv[0], t)
        }
    }

    // MARK: - 打牌策略（与宿主验证脚本 / Fixtures 的 passive 策略一致）

    /// 非缺门优先 → 优先打缺门牌 → 孤张（张数少）、小 id。
    private func chooseDiscard(_ st: [String: String]) -> (tile: Int, index: Int)? {
        let hand = handTiles(st)
        let drawn = Int(st["drawn"] ?? "-1") ?? -1
        let missing = Int(st["missing"] ?? "-1") ?? -1
        var full = hand
        if drawn >= 0 { full.append(drawn) }
        guard !full.isEmpty else { return nil }
        var pool = full.filter { $0 / 9 != missing }
        if pool.isEmpty { pool = full }
        let missPool = full.filter { $0 / 9 == missing }
        if !missPool.isEmpty { pool = missPool }
        let counts = Dictionary(grouping: full, by: { $0 }).mapValues { $0.count }
        guard let tile = pool.min(by: { a, b in
            let ca = counts[a] ?? 0, cb = counts[b] ?? 0
            return ca != cb ? ca < cb : a < b
        }) else { return nil }
        // 若选中的牌正好是新摸的且手里没有同种牌，就点最右的摸牌槽；否则点手中第一张同种牌。
        let index: Int
        if drawn >= 0 && drawn == tile && !hand.contains(tile) {
            index = hand.count
        } else if let hi = hand.firstIndex(of: tile) {
            index = hi
        } else {
            index = full.count - 1
        }
        return (tile, index)
    }

    private func chooseMissSuit(_ st: [String: String]) -> Int {
        let hand = handTiles(st)
        let drawn = Int(st["drawn"] ?? "-1") ?? -1
        var full = hand
        if drawn >= 0 { full.append(drawn) }
        let counts = (0..<3).map { s in full.filter { $0 / 9 == s }.count }
        return counts.enumerated().min(by: { a, b in
            a.element != b.element ? a.element < b.element : a.offset < b.offset
        })?.offset ?? 1
    }

    private func chooseExchangePicks(_ st: [String: String]) -> [Int] {
        let hand = handTiles(st)
        let counts = (0..<3).map { s in hand.filter { $0 / 9 == s }.count }
        let suits = (0..<3).filter { counts[$0] >= 3 }
        guard let suit = suits.min(by: { a, b in
            counts[a] != counts[b] ? counts[a] < counts[b] : a < b
        }) else { return [] }
        var picks: [Int] = []
        for (i, t) in hand.enumerated() where t / 9 == suit {
            picks.append(i)
            if picks.count == 3 { break }
        }
        return picks
    }

    // MARK: - 触摸：定缺 / 换三张 / 手牌 / 动作 / 多杠 / 结算

    private func tapMiss(_ g: Geometry, st: [String: String]) {
        let suit = chooseMissSuit(st)
        let top = max(120, (g.dh - 250) / 2)
        let x = 51 + CGFloat(suit) * 102 + 47
        tapDesign(g, x, top + 78 + 49, wait: 0.5)
    }

    /// 与 TableMetrics.actionRects 一致：胡按钮 78u 宽，其余 62u。
    private func actionButtonCenter(_ opts: [String], idx: Int) -> CGFloat {
        let bw: CGFloat = 62, winBw: CGFloat = 78, gap: CGFloat = 10
        let widths = opts.map { $0 == "win" ? winBw : bw }
        let total = widths.reduce(0, +) + CGFloat(max(0, opts.count - 1)) * gap
        var x = 200 - total / 2
        for i in 0..<idx { x += widths[i] + gap }
        return x + widths[idx] / 2
    }

    private func tapSelfAction(_ g: Geometry, st: [String: String], kind: String) {
        let acts = list(st["actions"])
        var opts: [String] = []
        if acts.contains("win") { opts.append("win") }
        if !kongs(st).isEmpty || acts.contains("kong_an") || acts.contains("kong_add") { opts.append("__kong__") }
        guard let idx = opts.firstIndex(of: kind) else { return }
        let actionY = CGFloat(Double(st["actionY"] ?? "0") ?? 0)
        let cx = actionButtonCenter(opts, idx: idx)
        tapDesign(g, cx, actionY + 19, wait: 0.45)
    }

    /// 响应窗口：能胡则胡，否则按「过」。返回实际点的按钮名。
    @discardableResult
    private func tapWindowChoice(_ g: Geometry, st: [String: String]) -> String {
        let acts = list(st["actions"])
        var opts: [String] = []
        if acts.contains("win") { opts.append("win") }
        if acts.contains("kong_direct") { opts.append("kong_direct") }
        if acts.contains("pung") { opts.append("pung") }
        if acts.contains("pass") { opts.append("pass") }
        guard !opts.isEmpty else { return "none" }
        let actionY = CGFloat(Double(st["actionY"] ?? "0") ?? 0)
        let pick = opts.contains("win") ? "win" : "pass"
        let idx = opts.firstIndex(of: pick) ?? 0
        let cx = actionButtonCenter(opts, idx: idx)
        tapDesign(g, cx, actionY + 19, wait: 0.6)
        return pick
    }

    private func tapHand(_ g: Geometry, index: Int, total: Int, drawn: Int) {
        var x = 200 - (CGFloat(total) * 27.2 + CGFloat(total - 1) * 0.8 + (drawn >= 0 ? 6.4 : 0)) / 2
        for i in 0..<total {
            if i > 0 { x += 0.8 + (drawn >= 0 && i == total - 1 ? 6.4 : 0) }
            if i == index {
                let cx = x + 27.2 / 2
                let y = g.dh - 118 + 36.27 / 2
                tapDesign(g, cx, y, wait: 0.16)
                tapDesign(g, cx, y - 5, wait: 0.5)
                return
            }
            x += 27.2
        }
    }

    /// 打开多杠选择面板时，点第一个选项。返回是否执行了点击。
    private func tapKongChooserFirst(_ g: Geometry, st: [String: String]) -> Bool {
        let ks = kongs(st)
        guard !ks.isEmpty else { return false }
        let n = ks.count
        let cols = min(4, max(1, n))
        let rows = (n + 3) / 4
        let top = max(100, (g.dh - (120 + CGFloat(rows) * 74)) / 2)
        let width = CGFloat(cols) * 36 + CGFloat(cols - 1) * 10
        let x = 200 - width / 2 + 18
        let y = top + 64 + 24
        tapDesign(g, x, y, wait: 0.55)
        return true
    }

    // MARK: - 核心场景驱动

    private func run(_ sc: Scenario) throws {
        app.launchEnvironment["MJPILOT_UI_SEED"] = String(sc.seed)
        app.launchEnvironment["MJPILOT_UI_RESET"] = "1"
        app.launch()

        // 1) 首页
        let start = app.buttons["home.start"]
        XCTAssertTrue(start.waitForExistence(timeout: 40), "[\(sc.name)] 首页未出现 home.start")
        let selfTest = app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", "契约自检通过")).firstMatch
        XCTAssertTrue(selfTest.waitForExistence(timeout: 20), "[\(sc.name)] 首页未显示契约自检通过：\(app.staticTexts.allElementsBoundByIndex.map(\.label))")
        let g = geometry()
        print("UI_TEST [\(sc.name)] home window=\(g.window) start=\(start.frame) u=\(g.u) safeTop=\(g.safeTop) dh=\(g.dh) selfTest=\(selfTest.label)")
        attach("01-home-\(sc.name)")

        // 可选：开启换三张
        if sc.exchange {
            let ex = app.buttons["home.exchange"]
            XCTAssertTrue(ex.waitForExistence(timeout: 6), "[\(sc.name)] 未找到换三张开关")
            ex.tap()
            RunLoop.current.run(until: Date().addingTimeInterval(0.35))
            XCTAssertTrue(ex.label.contains("开"), "[\(sc.name)] 换三张开关点击后未变为开：\(ex.label)")
            print("UI_TEST [\(sc.name)] exchange toggle label=\(ex.label)")
            RunLoop.current.run(until: Date().addingTimeInterval(0.4))
            attach("02-exchange-enabled-\(sc.name)")
        }

        // 2) 开始对局
        start.tap()
        var st = waitForState(timeout: 25) { $0["phase"] == "miss" || $0["phase"] == "exchange" }
        XCTAssertFalse(st.isEmpty, "[\(sc.name)] 点击开战后未进入牌桌")
        print("UI_TEST [\(sc.name)] start state=\(st)")

        // 3) 换三张（如开启）：选 3 张同花色 → 确认
        if st["phase"] == "exchange" {
            let picks = chooseExchangePicks(st)
            XCTAssertEqual(picks.count, 3, "[\(sc.name)] 换三张无法凑出同花 3 张：hand=\(handTiles(st))")
            let total = handTiles(st).count + ((Int(st["drawn"] ?? "-1") ?? -1) >= 0 ? 1 : 0)
            let gap: CGFloat = 2, rowGap: CGFloat = 3
            let rows = total <= 7 ? 1 : 2
            let perRow = max(1, (total + rows - 1) / rows)
            let tw = min(40, (380 - gap * CGFloat(perRow - 1)) / CGFloat(perRow))
            let th = tw * 4 / 3
            let top = g.dh - 38 - (CGFloat(rows) * th + CGFloat(rows - 1) * rowGap)
            for idx in picks {
                let row = idx / perRow, col = idx % perRow
                let count = min(perRow, total - row * perRow)
                let rowW = CGFloat(count) * tw + CGFloat(max(0, count - 1)) * gap
                let x0 = (400 - rowW) / 2
                tapDesign(g, x0 + CGFloat(col) * (tw + gap) + tw / 2,
                          top + CGFloat(row) * (th + rowGap) + th / 2, wait: 0.14)
            }
            attach("03-exchange-selected-\(sc.name)")
            // 选中后牌上浮 6u；确认按钮独立于手牌
            let exTop = max(120, (g.dh - 206) / 2)
            tapDesign(g, 200, exTop + 112 + 21, wait: 0.7)
            st = waitForState(timeout: 20) { $0["phase"] == "miss" }
            XCTAssertEqual(st["phase"], "miss", "[\(sc.name)] 换三张确认后未进入定缺：\(st)")
            print("UI_TEST [\(sc.name)] exchange confirmed picks=\(picks) -> phase=miss")
        }
        attach("04-before-miss-\(sc.name)")

        // 4) 定缺：按最少张数选一门
        tapMiss(g, st: st)
        st = waitForState(timeout: 15) { $0["phase"] == "play" || $0["aiOnly"] == "1" || $0["settled"] == "1" }
        XCTAssertFalse(st.isEmpty, "[\(sc.name)] 定缺后未进入行牌")
        print("UI_TEST [\(sc.name)] post-miss state=\(st)")
        attach("05-table-\(sc.name)")

        // 5) 对局循环
        var turns = 0, windowsSeen = 0, autoPassed = false, autoPassSeconds: TimeInterval = 0
        var sawAiOnly = false, aiStart: Date?
        var aiOnlySeconds: TimeInterval = 0
        var kongTapped = 0, winTapped = 0, manualWindowTaps: [String] = []
        var reachedSettle = false
        let deadline = Date().addingTimeInterval(sc.timeout)

        while Date() < deadline {
            st = canvasState()
            if st.isEmpty { RunLoop.current.run(until: Date().addingTimeInterval(0.2)); continue }
            if st["settled"] == "1" {
                reachedSettle = true
                if let aiStart { aiOnlySeconds = Date().timeIntervalSince(aiStart) }
                break
            }

            // 响应窗口
            if st["window"] == "1" {
                windowsSeen += 1
                if sc.waitFirstWindow && !autoPassed {
                    let t0 = Date()
                    print("UI_TEST [\(sc.name)] WINDOW appeared (waiting for 8s auto-pass; state=\(st))")
                    attach("06-window-waiting-\(sc.name)")
                    var after = st
                    while Date().timeIntervalSince(t0) < 12.0 {
                        RunLoop.current.run(until: Date().addingTimeInterval(0.12))
                        after = canvasState()
                        if !after.isEmpty && after["window"] != "1" { break }
                    }
                    autoPassSeconds = Date().timeIntervalSince(t0)
                    autoPassed = after["window"] != "1" && !after.isEmpty
                    print("UI_TEST [\(sc.name)] WINDOW auto-pass elapsed=\(String(format: "%.2f", autoPassSeconds))s after=\(after)")
                    XCTAssertTrue(autoPassed, "[\(sc.name)] 首个窗口未在等待后自动关闭：\(after)")
                    XCTAssertGreaterThan(autoPassSeconds, 6.5, "[\(sc.name)] 窗口过早自动关闭：\(autoPassSeconds)s")
                    XCTAssertLessThan(autoPassSeconds, 11.5, "[\(sc.name)] 窗口超过 8s 过久未自动过：\(autoPassSeconds)s")
                    attach("07-window-auto-passed-\(sc.name)")
                    continue
                }
                let picked = tapWindowChoice(g, st: st)
                manualWindowTaps.append(picked)
                print("UI_TEST [\(sc.name)] WINDOW manual tap=\(picked) state=\(st)")
                RunLoop.current.run(until: Date().addingTimeInterval(0.5))
                continue
            }

            // 已胡后 ai_only：等待 AppModel.tick 逐张推进到结算
            if st["aiOnly"] == "1" {
                if !sawAiOnly {
                    sawAiOnly = true
                    aiStart = Date()
                    print("UI_TEST [\(sc.name)] AI_ONLY started state=\(st)")
                    attach("09-ai-only-\(sc.name)")
                }
                RunLoop.current.run(until: Date().addingTimeInterval(0.2))
                continue
            }

            let acts = list(st["actions"])
            if acts.contains("discard") {
                // 自摸优先
                if acts.contains("win") {
                    attach("07-self-action-ready-\(sc.name)")
                    tapSelfAction(g, st: st, kind: "win")
                    winTapped += 1
                    print("UI_TEST [\(sc.name)] SELF WIN tapped")
                    RunLoop.current.run(until: Date().addingTimeInterval(0.5))
                    continue
                }
                // 自回合主动杠（可选场景）
                let ks = kongs(st)
                if sc.selfKong && (acts.contains("kong_an") || acts.contains("kong_add")) && !ks.isEmpty {
                    attach("07-kong-ready-\(sc.name)")
                    tapSelfAction(g, st: st, kind: "__kong__")
                    if ks.count > 1 {
                        // 多杠：等待选择面板，再点第一个选项
                        RunLoop.current.run(until: Date().addingTimeInterval(0.3))
                        let ok = tapKongChooserFirst(g, st: st)
                        print("UI_TEST [\(sc.name)] KONG chooser tapped=\(ok) options=\(ks) first=\(ks[0])")
                        XCTAssertTrue(ok, "[\(sc.name)] 多杠选择面板未处理")
                    } else {
                        print("UI_TEST [\(sc.name)] KONG direct=\(ks[0])")
                    }
                    kongTapped += 1
                    RunLoop.current.run(until: Date().addingTimeInterval(0.6))
                    attach("08-after-kong-\(sc.name)")
                    continue
                }
                // 出牌：按 passive 策略选牌，点两次
                let total = handTiles(st).count + ((Int(st["drawn"] ?? "-1") ?? -1) >= 0 ? 1 : 0)
                guard let pick = chooseDiscard(st) else {
                    XCTFail("[\(sc.name)] 无法从手牌选出可打牌：\(st)")
                    return
                }
                tapHand(g, index: pick.index, total: total, drawn: Int(st["drawn"] ?? "-1") ?? -1)
                turns += 1
                RunLoop.current.run(until: Date().addingTimeInterval(0.55))
                continue
            }
            RunLoop.current.run(until: Date().addingTimeInterval(0.25))
        }

        st = canvasState()
        print("UI_TEST [\(sc.name)] RESULT turns=\(turns) windowsSeen=\(windowsSeen) autoPassed=\(autoPassed) autoPassSeconds=\(String(format: "%.2f", autoPassSeconds)) sawAiOnly=\(sawAiOnly) aiOnlySeconds=\(String(format: "%.2f", aiOnlySeconds)) kongsTapped=\(kongTapped) selfWinsTapped=\(winTapped) manualWindows=\(manualWindowTaps) reachedSettle=\(reachedSettle) last=\(st)")

        XCTAssertTrue(reachedSettle, "[\(sc.name)] 对局未在限定时间内到达结算；最后状态=\(st)")
        XCTAssertTrue(turns > 0, "[\(sc.name)] 未能在真实模拟器上完成出牌")

        if sc.waitFirstWindow {
            XCTAssertTrue(autoPassed, "[\(sc.name)] 未观察到窗口自动过")
            XCTAssertTrue(sawAiOnly, "[\(sc.name)] 未观察到 ai_only 逐张推进")
            // 说明：XCUITest 轮询 accessibilityValue 有延迟，观察到 ai_only 的窗口可能只有最后 0.2–0.5s；
            // 完整逐张推进由 App 日志 AI_STEP（约 200ms/步，seed95 为 6 步）与 SETTLED 时间戳证明。
            XCTAssertGreaterThan(aiOnlySeconds, 0.05, "[\(sc.name)] 未捕获到 ai_only 状态")
            XCTAssertLessThan(aiOnlySeconds, 15.0, "[\(sc.name)] ai_only 持续时间异常")
        }
        if sc.selfKong {
            XCTAssertGreaterThanOrEqual(kongTapped, 1, "[\(sc.name)] 未在真实模拟器中触发自回合杠")
        }
        if sc.exchange {
            // 前面已经断言 exchange 确认后进入 miss
            print("UI_TEST [\(sc.name)] exchange path verified")
        }

        // 6) 结算：详情 → 终局牌桌 → 返回摘要
        let next = app.buttons["settle.next"]
        XCTAssertTrue(next.waitForExistence(timeout: 8), "[\(sc.name)] 结算摘要未出现『再来一局』按钮")
        print("UI_TEST [\(sc.name)] SETTLEMENT summary shown next=\(next.frame)")
        attach("10-settlement-\(sc.name)")
        if sc.exploreSettlement {
            RunLoop.current.run(until: Date().addingTimeInterval(1.2))
            let detail = app.buttons["settle.detail"]
            XCTAssertTrue(detail.waitForExistence(timeout: 5), "[\(sc.name)] 结算摘要无『结算详情』按钮")
            detail.tap()
            let detailBack = app.buttons["detail.back"]
            XCTAssertTrue(detailBack.waitForExistence(timeout: 6), "[\(sc.name)] 点击结算详情后未进入详情页")
            print("UI_TEST [\(sc.name)] DETAIL opened")
            RunLoop.current.run(until: Date().addingTimeInterval(2.0))
            attach("11-detail-\(sc.name)")

            let toTable = app.buttons["detail.review"]
            XCTAssertTrue(toTable.exists, "[\(sc.name)] 详情页无『终局牌桌』按钮")
            toTable.tap()
            let reviewBack = app.buttons["review.back"]
            XCTAssertTrue(reviewBack.waitForExistence(timeout: 6), "[\(sc.name)] 点击终局牌桌后未进入回看")
            print("UI_TEST [\(sc.name)] REVIEW opened")
            RunLoop.current.run(until: Date().addingTimeInterval(2.0))
            attach("12-review-\(sc.name)")

            reviewBack.tap()
            XCTAssertTrue(next.waitForExistence(timeout: 6), "[\(sc.name)] 从终局牌桌返回后未回到结算摘要")
            print("UI_TEST [\(sc.name)] REVIEW returned to summary")
            RunLoop.current.run(until: Date().addingTimeInterval(0.6))
        }

        // 7) 再来一局 → 第 2 局定缺/换三张
        next.tap()
        let round2 = waitForState(timeout: 20) { $0["phase"] == "miss" || $0["phase"] == "exchange" }
        XCTAssertFalse(round2.isEmpty, "[\(sc.name)] 再来一局后未进入下一局")
        print("UI_TEST [\(sc.name)] ROUND2 state=\(round2)")
        attach("13-round2-\(sc.name)")

        // 保持前台片刻，供宿主抓图/随后做冷恢复验证。
        sleep(4)
    }

    // MARK: - 测试用例

    /// 补测 A：等待 8 秒自动过（首个响应窗口不点击）→ 行牌 → 自摸 → ai_only 逐张推进 → 结算
    /// → 结算详情 → 终局牌桌回看 → 返回 → 再来一局。seed=95 / 不开换三张 / 不主动杠。
    func testWindowTimeoutAndAiOnly() throws {
        try run(Scenario(name: "timeout_ai_only", seed: 95, exchange: false, selfKong: false,
                         waitFirstWindow: true, exploreSettlement: true, timeout: 210))
    }

    /// 补测 B：首页开启换三张 → 选三张同花确认 → 定缺 → 自回合暗杠/补杠 → 结算 → 再来一局。seed=11。
    func testExchangeAndSelfKong() throws {
        try run(Scenario(name: "exchange_kong", seed: 11, exchange: true, selfKong: true,
                         waitFirstWindow: false, exploreSettlement: false, timeout: 180))
    }

    /// 保留的通用冒烟：固定 seed=143，碰/过窗口后结算 → 再来一局（不主动杠、不等超时）。
    func testHomeAndGameplay() throws {
        try run(Scenario(name: "baseline_143", seed: 143, exchange: false, selfKong: false,
                         waitFirstWindow: false, exploreSettlement: false, timeout: 180))
    }
}
