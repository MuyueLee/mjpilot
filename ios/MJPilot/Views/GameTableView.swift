//
//  GameTableView.swift — 牌桌页面：Canvas 绘制 + 点击命中 + 结算浮层 + 提示/离开确认。
//
//  交互仅把玩家意图发给 AppModel（再经 bridge 校验）；所有合法动作、状态与结算来自核心。
//
import SwiftUI
import CoreGraphics
#if os(iOS)
import UIKit
#endif

struct GameTableView: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    @State private var settleMode: SettleMode
    @State private var wasSettled = false
    @State private var selectedIndex: Int?
    @State private var exchangePicks: [Int] = []
    @State private var kongChooser = false
    @State private var handSignature = ""

    init(initialSettleMode: SettleMode = .summary,
         initialSelectedIndex: Int? = nil,
         initialExchangePicks: [Int] = [],
         initialKongChooser: Bool = false) {
        _settleMode = State(initialValue: initialSettleMode)
        _selectedIndex = State(initialValue: initialSelectedIndex)
        _exchangePicks = State(initialValue: initialExchangePicks)
        _kongChooser = State(initialValue: initialKongChooser)
    }

    var body: some View {
        GeometryReader { geo in
            if let st = model.state {
                let w = max(1, geo.size.width)
                let h = max(1, geo.size.height)
                let u = w / 400
                let dh = h / u
                let metrics = TableMetrics(state: st, dh: dh, u: u)
                ZStack {
                    CanvasView { context, _ in
                        let renderer = TableRenderer(
                            state: st, metrics: metrics,
                            selectedIndex: selectedIndex,
                            exchangePicks: exchangePicks,
                            windowRemaining: model.windowRemaining,
                            managed: model.managed,
                            reviewing: settleMode == .tableReview && st.settled,
                            kongChooser: kongChooser,
                            pulse: model.pulseTick
                        )
                        renderer.draw(&context)
                    }
                    .contentShape(Rectangle())
                    .gesture(
                        DragGesture(minimumDistance: 0).onEnded { value in
                            handleTap(at: value.location, state: st, metrics: metrics)
                        }
                    )
                    // 让 VoiceOver/XCUITest 能读到当前牌桌状态；点击仍由命中布局处理。
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel("牌桌")
                    .accessibilityValue(
                        "phase=\(st.phase);actions=\(st.actions.joined(separator: ","));"
                        + "drawn=\(st.drawn);hand=\(st.hand.count);"
                        + "handTiles=\(st.hand.map(String.init).joined(separator: ","));"
                        + "missing=\(st.me.missing);"
                        + "kongs=\(st.kongs.map { "\($0.kind):\($0.tile)" }.joined(separator: ","));"
                        + "actionY=\(String(format: "%.2f", metrics.actionTop));"
                        + "window=\(st.window != nil ? 1 : 0);aiOnly=\(st.aiOnly ? 1 : 0);"
                        + "settled=\(st.settled ? 1 : 0)"
                    )
                    .accessibilityIdentifier("table.canvas")

                    if st.settled, let _ = st.settle {
                        settlementOverlay(state: st)
                    }

                    if model.busy {
                        VStack(spacing: 0) {
                            Text(model.busyText ?? "思考中…")
                                .font(.system(size: 11 * u, weight: .semibold))
                                .foregroundColor(Palette.gold)
                                .padding(.horizontal, 14 * u)
                                .padding(.vertical, 7 * u)
                                .background(Capsule().fill(Color(hex: 0x071F17, alpha: 0.82)))
                                .overlay(Capsule().stroke(Color(hex: 0xE8C477, alpha: 0.55), lineWidth: 1 * u))
                        }
                        .position(x: w / 2, y: 54 * u)
                        .allowsHitTesting(false)
                    }

                    if let toast = model.toast {
                        Text(toast)
                            .font(.system(size: 11 * u, weight: .medium))
                            .foregroundColor(Color.white)
                            .multilineTextAlignment(.center)
                            .padding(.horizontal, 14 * u)
                            .padding(.vertical, 7 * u)
                            .background(Capsule().fill(Color(hex: 0x8A2921, alpha: 0.94)))
                            .overlay(Capsule().stroke(Palette.gold, lineWidth: 1 * u))
                            .frame(maxWidth: 330 * u)
                            .position(x: w / 2, y: 88 * u)
                            .allowsHitTesting(false)
                            .transition(.opacity)
                            .accessibilityIdentifier("toast")
                    }

                    if let notice = model.winNotice {
                        WinNoticeBlocker(notice: notice, u: u, reduceMotion: reduceMotion,
                                         remaining: model.winNoticeRemaining,
                                         onContinue: { model.acknowledgeWinNotice() })
                            .id(notice.id)
                    }
                }
                .frame(width: w, height: h)
                .animation(.easeInOut(duration: 0.16))
            } else {
                Color.clear
            }
        }
        .onChange(of: model.state) { newState in
            handleStateChange(newState)
        }
        .onChange(of: model.managed) { on in
            if on {
                selectedIndex = nil
                kongChooser = false
            }
        }
        .alert(isPresented: $model.showExitConfirm) {
            Alert(title: Text("离开牌桌"),
                  message: Text("当前牌局不会保留，确定返回大厅吗？"),
                  primaryButton: .destructive(Text("返回大厅")) { model.goHome() },
                  secondaryButton: .cancel(Text("继续打牌")) { model.cancelReturnHome() })
        }
    }

    // MARK: - 结算浮层

    @ViewBuilder
    private func settlementOverlay(state st: GameState) -> some View {
        switch settleMode {
        case .summary:
            SettlementSummaryView(
                state: st,
                onDetail: { settleMode = .detail },
                onReview: { settleMode = .tableReview },
                onNext: {
                    model.nextRound()
                    settleMode = .summary
                },
                onHome: { model.goHome() }
            )
        case .detail:
            SettlementDetailView(
                state: st,
                onBack: { settleMode = .summary },
                onShowTable: { settleMode = .tableReview }
            )
        case .tableReview:
            SettlementTableReviewOverlay(onReturn: { settleMode = .summary })
        }
    }

    // MARK: - 状态变化时清理本地选择态

    private func handleStateChange(_ newState: GameState?) {
        let settled = newState?.settled == true
        let sig = "\(newState?.round ?? 0)|\(newState?.phase ?? "")|\(newState?.hand.map(String.init).joined(separator: ",") ?? "")|\(newState?.drawn ?? -1)|\(newState?.actions.joined(separator: ",") ?? "")"
        if sig != handSignature {
            handSignature = sig
            selectedIndex = nil
            exchangePicks = []
            kongChooser = false
        }
        if settled {
            if !wasSettled { settleMode = .summary }
            selectedIndex = nil
            exchangePicks = []
            kongChooser = false
        } else {
            settleMode = .summary
        }
        wasSettled = settled
        // 状态变化后，若不在多杠选择或换三张/定缺阶段，强制关闭选择面板。
        if let st = newState, !(st.actions.contains("kong_an") || st.actions.contains("kong_add")) {
            kongChooser = false
        }
    }

    // MARK: - 点击处理

    private func handleTap(at location: CGPoint, state st: GameState, metrics m: TableMetrics) {
        guard model.winNotice == nil else { return }
        guard !st.settled, !model.showExitConfirm else { return }
        let p = CGPoint(x: location.x / m.u, y: location.y / m.u)
        guard let hit = TableHitLayout.hit(at: p, state: st, metrics: m,
                                           selectedIndex: selectedIndex,
                                           exchangePicks: exchangePicks,
                                           kongChooser: kongChooser) else { return }

        if st.isExchangeTurn {
            switch hit {
            case let .hand(index: idx, tile: tile):
                toggleExchangePick(index: idx, tile: tile, state: st)
            case .exchangeConfirm:
                submitExchange(state: st)
            default:
                break
            }
            return
        }

        if st.isMissTurn {
            if case let .miss(suit) = hit {
                model.send(kind: "miss", suit: suit)
            }
            return
        }

        if kongChooser {
            if case let .kong(kind, tile) = hit {
                kongChooser = false
                model.send(kind: kind, tile: tile)
            }
            return
        }

        switch hit {
        case .home:
            model.requestReturnHome()
        case .manage:
            selectedIndex = nil
            kongChooser = false
            model.toggleManaged()
        case let .action(kind):
            // 托管中由 auto_step 代理决策，界面上的胡/杠/碰/过不再接受人工点击（与 Android 一致）。
            guard !model.managed else { return }
            if kind == "__kong__" {
                if st.kongs.count == 1 {
                    let k = st.kongs[0]
                    model.send(kind: k.kind, tile: k.tile)
                } else if st.kongs.count > 1 {
                    kongChooser = true
                }
            } else if kind == "pass" || kind == "pung" || kind == "kong_direct" || kind == "win" {
                selectedIndex = nil
                model.send(kind: kind)
            }
        case let .hand(index: idx, tile: tile):
            guard !model.managed, st.actions.contains("discard") else { return }
            if selectedIndex == idx {
                selectedIndex = nil
                model.send(kind: "discard", tile: tile)
            } else {
                selectedIndex = idx
            }
        default:
            break
        }
    }

    private func toggleExchangePick(index: Int, tile: Int, state st: GameState) {
        if let pos = exchangePicks.firstIndex(of: index) {
            exchangePicks.remove(at: pos)
            return
        }
        if exchangePicks.count >= 3 {
            model.showToast("最多只能选3张")
            return
        }
        if let firstIdx = exchangePicks.first {
            let firstTile = TableMetrics.handTileAt(st, index: firstIdx)
            if firstTile >= 0 && tile >= 0 && firstTile / 9 != tile / 9 {
                model.showToast("三张牌必须同一花色")
                return
            }
        }
        exchangePicks.append(index)
    }

    private func submitExchange(state st: GameState) {
        guard exchangePicks.count == 3 else {
            model.showToast("请选择3张同花色牌")
            return
        }
        let tiles = exchangePicks.compactMap { TableMetrics.handTileAt(st, index: $0) }
        guard tiles.count == 3, let first = tiles.first, tiles.allSatisfy({ $0 / 9 == first / 9 }) else {
            model.showToast("三张牌必须同一花色")
            return
        }
        let ok = model.send(kind: "exchange", tiles: tiles)
        if ok { exchangePicks = [] }
    }
}

/// 首页/对局顶部临时提示（无状态、仅展示）。
struct ToastBanner: View {
    let text: String
    let u: CGFloat
    var body: some View {
        Text(text)
            .font(.system(size: 11 * u, weight: .medium))
            .foregroundColor(Color.white)
            .multilineTextAlignment(.center)
            .padding(.horizontal, 14 * u)
            .padding(.vertical, 7 * u)
            .background(Capsule().fill(Color(hex: 0x8A2921, alpha: 0.94)))
            .overlay(Capsule().stroke(Palette.gold, lineWidth: 1 * u))
    }
}


/// 胡牌确认条 + 全屏遮罩：点击任意非确认条区域被吞掉，点击确认条提前继续。
/// 只做视觉与文字提示，不使用声音或触感。
struct WinNoticeBlocker: View {
    let notice: WinNotice
    let u: CGFloat
    let reduceMotion: Bool
    let remaining: Int
    let onContinue: () -> Void
    @State private var revealed = false

    var body: some View {
        ZStack(alignment: .top) {
            Color.black.opacity(0.40)
                .contentShape(Rectangle())
                .onTapGesture { }

            banner
                .frame(width: 360 * u, height: 64 * u)
                .contentShape(Rectangle())
                .onTapGesture { onContinue() }
                .offset(y: 38 * u + (revealed ? 0 : -14 * u))
                .opacity(revealed ? 1 : 0)
                .accessibilityElement(children: .ignore)
                .accessibilityLabel(notice.speech)
                .accessibilityAddTraits(.isButton)
                .accessibilityIdentifier("win.notice")
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .onAppear {
            if reduceMotion {
                revealed = true
            } else {
                withAnimation(.easeOut(duration: 0.16)) { revealed = true }
            }
            #if os(iOS)
            UIAccessibility.post(notification: .announcement, argument: notice.speech)
            #endif
        }
    }

    private var banner: some View {
        ZStack(alignment: .topTrailing) {
            RoundedRectangle(cornerRadius: 14 * u, style: .continuous)
                .fill(Color(hex: 0x061F17, alpha: 0.93))
                .overlay(RoundedRectangle(cornerRadius: 14 * u, style: .continuous)
                    .stroke(Palette.gold, lineWidth: 1.5 * u))
            HStack(alignment: .top, spacing: 10 * u) {
                Text("胡")
                    .font(.system(size: 18 * u, weight: .bold))
                    .foregroundColor(Color(hex: 0xFFF4D8))
                    .frame(width: 34 * u, height: 34 * u)
                    .background(RoundedRectangle(cornerRadius: 8 * u, style: .continuous)
                        .fill(Color(hex: 0xC5433A)))
                    .overlay(RoundedRectangle(cornerRadius: 8 * u, style: .continuous)
                        .stroke(Color(hex: 0xFFD98A), lineWidth: 1.2 * u))
                VStack(alignment: .leading, spacing: 3 * u) {
                    Text(notice.title)
                        .font(.system(size: 14 * u, weight: .bold))
                        .foregroundColor(Color(hex: 0xFFF4D8))
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                    Text("\(notice.subtitle) · 剩 \(max(1, remaining))s")
                        .font(.system(size: 10.5 * u, weight: .regular))
                        .foregroundColor(Palette.muted)
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                }
                .padding(.trailing, 58 * u)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 10 * u)
            .padding(.top, 12 * u)

            Text(notice.tag)
                .font(.system(size: 10.5 * u, weight: .bold))
                .foregroundColor(.white)
                .padding(.horizontal, 7 * u)
                .padding(.vertical, 3.5 * u)
                .background(RoundedRectangle(cornerRadius: 8 * u, style: .continuous)
                    .fill(notice.selfdraw ? Color(hex: 0x1F8A5B) : Color(hex: 0xB5532A)))
                .padding(.top, 10 * u)
                .padding(.trailing, 10 * u)
        }
        .frame(width: 360 * u, height: 64 * u)
    }
}
