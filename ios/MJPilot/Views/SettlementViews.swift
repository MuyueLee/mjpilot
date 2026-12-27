//
//  SettlementViews.swift — 本局结算摘要、得分明细、终局牌桌回看（纯 SwiftUI + Canvas 牌面）。
//
//  展示所需数据全部来自 bridge 的 settle 字段：
//    rows[]   ：名次、本局得失、累计分、胡牌番型/花猪/查叫描述、副露+手牌+胡牌张
//    wins[]   ：各家的胡牌张（金框「胡」角标）
//    ledger[] ：逐笔转移（from/to/points/kind/reason），详情页按「对方+原因」合并
//  不在 Swift 侧计算任何分数；delta/ledger 均由 mjpilot.core.score 产出。
//
import SwiftUI
import CoreGraphics

// MARK: - 结算牌面行（Canvas）

struct SettlementTilesView: View {
    let row: SettleRow
    let winTile: Int?
    let u: CGFloat

    var body: some View {
        CanvasView { ctx, size in
            draw(ctx: &ctx, size: size)
        }
    }

    private func draw(ctx: inout DrawContext, size: CGSize) {
        let gapD: CGFloat = 1.0, groupGapD: CGFloat = 4.0
        let nHand = row.hand.count
        let nWin = (winTile != nil) ? 1 : 0
        let hasMelds = !row.melds.isEmpty
        let maxW = size.width / u
        let maxH = size.height / u
        var th = max(12, min(maxH, 30))
        var tw = th * 0.75
        var gap = gapD
        var groupGap = groupGapD

        func gw(_ kind: String) -> CGFloat {
            switch kind {
            case "pung", "kong_add": return 3 * tw + 2 * gap
            case "kong_direct": return 3 * tw + th + 3 * gap
            default: return 4 * tw + 3 * gap
            }
        }
        func meldsWidth() -> CGFloat {
            var w: CGFloat = 0
            for (i, m) in row.melds.enumerated() {
                w += gw(m.kind)
                if i < row.melds.count - 1 { w += groupGap }
            }
            return w
        }

        if hasMelds {
            var extra: CGFloat = 4
            if nHand > 0 || nWin > 0 { extra += 10 }
            if nWin > 0 { extra += 4 }
            let handW = CGFloat(nHand) * tw + CGFloat(max(0, nHand - 1)) * gap
            let need = meldsWidth() + handW + CGFloat(nWin) * tw + extra
            if need > maxW {
                let k = maxW / need
                th *= k; tw *= k; gap *= k; groupGap *= k
            }
        } else if nHand + nWin > 0 {
            let handW = CGFloat(nHand) * tw + CGFloat(max(0, nHand - 1)) * gap + (nWin > 0 ? 3 + tw : 0)
            if handW > maxW {
                let k = maxW / handW
                th *= k; tw *= k; gap *= k; groupGap *= k
            }
        }

        let y = max(0, (maxH - th) / 2)
        var x: CGFloat = 0
        if hasMelds {
            let mw = meldsWidth()
            let bg = CGRect(x: (x - 2) * u, y: (y - 2) * u, width: (mw + 4) * u, height: (th + 4) * u)
            ctx.fill(Path(roundedRect: bg, cornerRadius: 3.5 * u),
                     with: .color(Color(hex: 0xE8C477, alpha: 0.15)))
            ctx.stroke(Path(roundedRect: bg, cornerRadius: 3.5 * u),
                       with: .color(Color(hex: 0xE8C477, alpha: 0.65)), lineWidth: 0.9 * u)
            for (i, m) in row.melds.enumerated() {
                if i > 0 { x += groupGap }
                drawMeld(&ctx, m, x: x, y: y, tw: tw, th: th, gap: gap, ownerSeat: row.seat)
                x += gw(m.kind)
            }
            x += 4
            if nHand > 0 || nWin > 0 {
                ctx.fill(Path(CGRect(x: (x + 1) * u, y: (y + 1) * u, width: 1.2 * u, height: (th - 2) * u)),
                         with: .color(Color(hex: 0xE8C477, alpha: 0.6)))
                x += 6
            }
        }
        for tile in row.hand {
            TileArt.draw(tile: tile, rect: CGRect(x: x * u, y: y * u, width: tw * u, height: th * u),
                         in: &ctx, u: u)
            x += tw + gap
        }
        if let winTile {
            x += 3
            var style = TileStyle()
            style.winning = true
            TileArt.draw(tile: winTile, rect: CGRect(x: x * u, y: y * u, width: tw * u, height: th * u),
                         in: &ctx, u: u, style: style)
        }
    }

    private func drawMeld(_ ctx: inout DrawContext, _ m: MeldInfo, x: CGFloat, y: CGFloat,
                          tw: CGFloat, th: CGFloat, gap: CGFloat, ownerSeat: Int) {
        let tile = m.tile
        let backing = Color(hex: 0x0C3626)
        switch m.kind {
        case "pung":
            for k in 0..<3 {
                TileArt.draw(tile: tile, rect: CGRect(x: (x + CGFloat(k) * (tw + gap)) * u, y: y * u,
                                                      width: tw * u, height: th * u), in: &ctx, u: u)
            }
        case "kong_add":
            for k in 0..<3 {
                TileArt.draw(tile: tile, rect: CGRect(x: (x + CGFloat(k) * (tw + gap)) * u, y: y * u,
                                                      width: tw * u, height: th * u), in: &ctx, u: u)
            }
            let ox = x + 1.5 * tw + 1.5 * gap
            let rad = tw * 0.10
            ctx.fill(Path(roundedRect: CGRect(x: ox * u, y: y * u, width: tw * u, height: th * u),
                          cornerRadius: rad * u), with: .color(backing))
            TileArt.draw(tile: tile, rect: CGRect(x: ox * u, y: y * u, width: tw * u, height: th * u),
                         in: &ctx, u: u)
            let scale = tw / TableMetrics.tileW
            let darkW = 0.8 * scale, goldW = 1.4 * scale
            let dark = Path(roundedRect: CGRect(x: (ox - darkW) * u, y: (y - darkW) * u,
                                                width: (tw + 2 * darkW) * u, height: (th + 2 * darkW) * u),
                            cornerRadius: (rad + darkW) * u)
            ctx.stroke(dark, with: .color(Palette.tileOutlineDark), lineWidth: darkW * u)
            let gold = Path(roundedRect: CGRect(x: (ox - goldW * 0.2) * u, y: (y - goldW * 0.2) * u,
                                                width: (tw + goldW * 0.4) * u, height: (th + goldW * 0.4) * u),
                            cornerRadius: rad * u)
            ctx.stroke(gold, with: .color(Palette.gold), lineWidth: goldW * u)
        case "kong_direct":
            let from = m.from
            var sideways = -1
            if from >= 0 && from != ownerSeat {
                let rel = ((from - ownerSeat) % 4 + 4) % 4
                if rel == 1 { sideways = 3 }
                else if rel == 2 { sideways = 1 }
                else if rel == 3 { sideways = 0 }
            }
            var cx = x
            for s in 0..<4 {
                if s == sideways {
                    TileArt.drawRotated(tile: tile, cx: cx + th / 2, cy: y + th - tw / 2,
                                        w: tw, h: th, degrees: 90, in: &ctx, u: u)
                    cx += th + gap
                } else {
                    TileArt.draw(tile: tile, rect: CGRect(x: cx * u, y: y * u,
                                                          width: tw * u, height: th * u), in: &ctx, u: u)
                    cx += tw + gap
                }
            }
        case "kong_an":
            for k in 0..<3 {
                TileArt.drawBack(rect: CGRect(x: (x + CGFloat(k) * (tw + gap)) * u, y: y * u,
                                              width: tw * u, height: th * u), in: &ctx, u: u)
            }
            TileArt.draw(tile: tile, rect: CGRect(x: (x + 3 * (tw + gap)) * u, y: y * u,
                                                  width: tw * u, height: th * u), in: &ctx, u: u)
        default:
            for k in 0..<4 {
                TileArt.draw(tile: tile, rect: CGRect(x: (x + CGFloat(k) * (tw + gap)) * u, y: y * u,
                                                      width: tw * u, height: th * u), in: &ctx, u: u)
            }
        }
    }
}

// MARK: - 结算摘要

struct SettlementSummaryView: View {
    let state: GameState
    let onDetail: () -> Void
    let onReview: () -> Void
    let onNext: () -> Void
    let onHome: () -> Void

    var body: some View {
        GeometryReader { geo in
            let w = max(1, geo.size.width)
            let h = max(1, geo.size.height)
            let u = w / 400
            let panelH = max(420 * u, h - max(22 * u, h * 0.055) - max(14 * u, h * 0.022))
            let panelY = max(22 * u, h * 0.055) + panelH / 2
            ZStack {
                Color.black.opacity(0.80)
                SummaryPanel(state: state, u: u, onDetail: onDetail, onReview: onReview,
                             onNext: onNext, onHome: onHome)
                    .frame(width: 360 * u, height: panelH)
                    .settlementPanel(u: u)
                    .position(x: w / 2, y: panelY)
            }
            .frame(width: w, height: h)
        }
    }
}

private struct SummaryPanel: View {
    let state: GameState
    let u: CGFloat
    let onDetail: () -> Void
    let onReview: () -> Void
    let onNext: () -> Void
    let onHome: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            SummaryHeader(round: state.round, liuju: state.settle?.liuju == true, u: u)
            if let settle = state.settle, !settle.wins.isEmpty {
                Text(Self.winSummary(state: state, settle: settle))
                    .font(.system(size: 9.5 * u))
                    .foregroundColor(Palette.gold)
                    .multilineTextAlignment(.center)
                    .lineLimit(2)
                    .minimumScaleFactor(0.75)
                    .padding(.horizontal, 10 * u)
                    .padding(.bottom, 4 * u)
            }
            SummaryRowsView(state: state, rows: state.rankedSettleRows,
                            settle: state.settle, u: u)
                .frame(maxHeight: .infinity)
                .padding(.horizontal, 12 * u)
            if let settle = state.settle {
                Text("下一局庄家：\(state.seatLabel(settle.nextDealer, rows: settle.rows))")
                    .font(.system(size: 10 * u))
                    .foregroundColor(Palette.muted)
                    .padding(.vertical, 7 * u)
            }
            SummaryButtonsView(u: u, onDetail: onDetail, onReview: onReview,
                               onNext: onNext, onHome: onHome)
        }
    }

    private static func winSummary(state: GameState, settle: SettleInfo) -> String {
        var parts: [String] = []
        for w in settle.wins {
            let tile = TileNaming.name(w.tile)
            if w.selfdraw {
                parts.append("\(state.seatLabel(w.seat)) 自摸 \(tile)")
            } else {
                parts.append("\(state.seatLabel(w.seat)) 点炮胡 \(tile)（\(state.seatLabel(w.from))放炮）")
            }
        }
        return "本局胡牌：" + parts.joined(separator: "；")
    }
}

private struct SummaryHeader: View {
    let round: Int
    let liuju: Bool
    let u: CGFloat

    var body: some View {
        VStack(spacing: 0) {
            Text("本局结算")
                .font(Typography.serif(23 * u))
                .foregroundColor(Palette.gold)
                .padding(.top, 17 * u)
            Text("第 \(round) 局 · " + (liuju ? "流局 · 查叫 · " : "") + "累计记分")
                .font(.system(size: 10.5 * u))
                .foregroundColor(Palette.muted)
                .padding(.top, 5 * u)
                .padding(.bottom, 9 * u)
        }
    }
}

private struct SummaryRowsView: View {
    let state: GameState
    let rows: [SettleRow]
    let settle: SettleInfo?
    let u: CGFloat

    var body: some View {
        VStack(spacing: 5 * u) {
            ForEach(Array(rows.enumerated()), id: \.element.seat) { index, row in
                SummaryRowView(state: state, row: row, rank: index + 1,
                               settle: settle, u: u)
                    .frame(maxHeight: .infinity)
            }
        }
    }
}

private struct SummaryButtonsView: View {
    let u: CGFloat
    let onDetail: () -> Void
    let onReview: () -> Void
    let onNext: () -> Void
    let onHome: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 12 * u) {
                OutlinePillButton(title: "结算详情 ›", u: u, height: 32, action: onDetail)
                    .accessibilityIdentifier("settle.detail")
                OutlinePillButton(title: "终局牌桌 ›", u: u, height: 32, action: onReview)
                    .accessibilityIdentifier("settle.review")
            }
            .padding(.horizontal, 16 * u)
            HStack(spacing: 12 * u) {
                GoldPillButton(title: "再来一局", u: u, height: 42, action: onNext)
                    .accessibilityIdentifier("settle.next")
                OutlinePillButton(title: "返回大厅", u: u, height: 42, filled: true,
                                  action: onHome)
                    .accessibilityIdentifier("settle.home")
            }
            .padding(.horizontal, 16 * u)
            .padding(.top, 11 * u)
            .padding(.bottom, 14 * u)
        }
    }
}

private struct MyResultBadge: View {
    let u: CGFloat

    var body: some View {
        Text("我的成绩")
            .font(.system(size: 10.5 * u, weight: .bold))
            .foregroundColor(Color(hex: 0x143B2B))
            .padding(.horizontal, 6 * u)
            .padding(.vertical, 2 * u)
            .background(RoundedRectangle(cornerRadius: 5 * u).fill(Color(hex: 0xFFDB82)))
            .fixedSize()
    }
}

private struct ResultCardBackground: View {
    let mine: Bool
    let detail: Bool
    let u: CGFloat

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: (detail ? 12 : 10) * u, style: .continuous)
        shape.fill(mine ? Color(hex: 0x175A43) : Color.black.opacity(0.21))
            .overlay(shape.stroke(mine ? Color(hex: 0xFFDB82) :
                Color(hex: 0xE8C477, alpha: detail ? 0.20 : 0), lineWidth: (mine ? 1.8 : 0.8) * u))
    }
}

private struct SummaryRowView: View {
    let state: GameState
    let row: SettleRow
    let rank: Int
    let settle: SettleInfo?
    let u: CGFloat

    var body: some View {
        let total = state.totals.count > row.seat ? state.totals[row.seat] : row.delta
        let winTile = settle?.winningTile(for: row.seat)
        let mine = row.seat == state.me.seat
        VStack(alignment: .leading, spacing: 2.5 * u) {
            HStack(alignment: .firstTextBaseline) {
                Text("\(rank)")
                    .font(.system(size: 13.5 * u, weight: .bold))
                    .foregroundColor(rank == 1 ? Palette.gold : Palette.text)
                if mine { MyResultBadge(u: u) }
                if !mine || row.nick != "你" {
                    Text(row.nick)
                        .font(.system(size: 13.5 * u, weight: .bold))
                        .foregroundColor(rank == 1 ? Palette.gold : Palette.text)
                        .lineLimit(1)
                }
                Spacer(minLength: 4 * u)
                Text(signed(row.delta))
                    .font(.system(size: 16 * u, weight: .bold))
                    .foregroundColor(deltaColor(row.delta))
            }
            HStack(alignment: .firstTextBaseline) {
                Text(row.desc)
                    .font(.system(size: 10.5 * u))
                    .foregroundColor(Palette.muted)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer(minLength: 4 * u)
                Text("累计 \(signed(total))")
                    .font(.system(size: 9.5 * u))
                    .foregroundColor(Palette.gold)
                    .lineLimit(1)
            }
            SettlementTilesView(row: row, winTile: winTile, u: u)
                .frame(maxWidth: .infinity)
                .frame(height: 33 * u)
        }
        .padding(.horizontal, 11 * u)
        .padding(.vertical, 6 * u)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .background(ResultCardBackground(mine: mine, detail: false, u: u))
    }
}

// MARK: - 结算详情

struct SettlementDetailView: View {
    let state: GameState
    let onBack: () -> Void
    let onShowTable: () -> Void

    var body: some View {
        GeometryReader { geo in
            let w = max(1, geo.size.width)
            let h = max(1, geo.size.height)
            let u = w / 400
            let panelH = max(420 * u, h - 16 * u)
            ZStack {
                Color.black.opacity(0.80)
                DetailPanel(state: state, u: u, onBack: onBack, onShowTable: onShowTable)
                    .frame(width: 372 * u, height: panelH)
                    .settlementPanel(u: u)
                    .position(x: w / 2, y: h / 2)
            }
            .frame(width: w, height: h)
        }
    }
}

private struct DetailPanel: View {
    let state: GameState
    let u: CGFloat
    let onBack: () -> Void
    let onShowTable: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            DetailHeader(round: state.round, liuju: state.settle?.liuju == true,
                         u: u, onBack: onBack, onShowTable: onShowTable)
            DetailCardsScroller(state: state, u: u)
        }
    }
}

/// 自绘滚动容器：ImageRenderer（macOS 主机截图）不会绘制 ScrollView 内容，
/// 且牌局详情卡片数量少，用拖拽偏移在所有平台都能得到确定性的渲染与滚动体验。
private struct DetailCardsScroller: View {
    let state: GameState
    let u: CGFloat

    @State private var offset: CGFloat = 0
    @State private var dragStart: CGFloat = 0

    var body: some View {
        GeometryReader { geo in
            let rows = state.rankedSettleRows
            let settle = state.settle
            let contentH = estimatedHeight(rows: rows, settle: settle)
            let maxScroll = max(0, contentH - geo.size.height)
            ZStack(alignment: .topLeading) {
                VStack(spacing: 7 * u) {
                    ForEach(Array(rows.enumerated()), id: \.element.seat) { index, row in
                        DetailCardView(state: state, row: row, rank: index + 1,
                                       rows: rows, settle: settle, u: u)
                    }
                }
                .padding(.horizontal, 10 * u)
                .padding(.top, 2 * u)
                .padding(.bottom, 18 * u)
                .frame(maxWidth: .infinity, alignment: .top)
                .offset(y: -offset)

                if maxScroll > 0.5 {
                    Text("上下滑动查看")
                        .font(.system(size: 8.6 * u))
                        .foregroundColor(Palette.gold)
                        .padding(.horizontal, 12 * u)
                        .padding(.vertical, 4 * u)
                        .background(Capsule().fill(Palette.panel.opacity(0.94)))
                        .overlay(Capsule().stroke(Color(hex: 0xE8C477, alpha: 0.55), lineWidth: 0.8 * u))
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                        .padding(.bottom, 3 * u)
                        .allowsHitTesting(false)
                }
            }
            .frame(width: geo.size.width, height: geo.size.height, alignment: .topLeading)
            .clipped()
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 8)
                    .onChanged { value in
                        offset = min(max(0, dragStart - value.translation.height), maxScroll)
                    }
                    .onEnded { _ in dragStart = offset }
            )
        }
    }

    private func estimatedHeight(rows: [SettleRow], settle: SettleInfo?) -> CGFloat {
        var h = 2 * u
        for row in rows {
            let entries = settle?.entries(for: row.seat, rows: rows) ?? []
            let lines = max(1, entries.count)
            h += (53 + 17 * CGFloat(lines)) * u
            h += 7 * u
        }
        return h + 18 * u
    }
}

private struct DetailHeader: View {
    let round: Int
    let liuju: Bool
    let u: CGFloat
    let onBack: () -> Void
    let onShowTable: () -> Void

    var body: some View {
        ZStack {
            VStack(spacing: 2 * u) {
                Text("结算详情")
                    .font(Typography.serif(20 * u))
                    .foregroundColor(Palette.gold)
                Text("第 \(round) 局 · " + (liuju ? "流局 · 查叫" : "本局结算") + " · 得分明细")
                    .font(.system(size: 9.5 * u))
                    .foregroundColor(Palette.muted)
            }
            HStack {
                Button(action: onBack) {
                    Text("‹ 返回")
                        .font(.system(size: 11 * u, weight: .semibold))
                        .foregroundColor(Palette.gold)
                        .frame(width: 62 * u, height: 25 * u)
                        .background(Capsule().fill(Color(hex: 0x204435, alpha: 0.6)))
                        .overlay(Capsule().stroke(Color(hex: 0xE8C477, alpha: 0.4), lineWidth: 1 * u))
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("detail.back")
                Spacer()
                Button(action: onShowTable) {
                    Text("终局牌桌")
                        .font(.system(size: 11 * u, weight: .semibold))
                        .foregroundColor(Palette.gold)
                        .frame(width: 72 * u, height: 25 * u)
                        .background(Capsule().fill(Color(hex: 0x204435, alpha: 0.6)))
                        .overlay(Capsule().stroke(Color(hex: 0xE8C477, alpha: 0.4), lineWidth: 1 * u))
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("detail.review")
            }
            .padding(.horizontal, 8 * u)
        }
        .padding(.top, 10 * u)
        .padding(.bottom, 8 * u)
    }
}

private struct DetailCardView: View {
    let state: GameState
    let row: SettleRow
    let rank: Int
    let rows: [SettleRow]
    let settle: SettleInfo?
    let u: CGFloat

    private var head: String {
        let dealer = state.dealer == row.seat
        var s = Seat.cn[(row.seat % 4 + 4) % 4]
        if row.seat != state.me.seat || row.nick != "你" { s += " · \(row.nick)" }
        if dealer { s += " · 庄" }
        return s
    }

    private var meta: String {
        let total = state.totals.count > row.seat ? state.totals[row.seat] : row.delta
        var s = ""
        if (0..<3).contains(row.missing) { s += "缺\(Suit.cn[row.missing]) · " }
        s += "累计 \(signed(total))"
        return s
    }

    var body: some View {
        let entries = settle?.entries(for: row.seat, rows: rows) ?? []
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .firstTextBaseline) {
                if row.seat == state.me.seat { MyResultBadge(u: u) }
                Text(head)
                    .lineLimit(1)
                    .font(.system(size: 12.5 * u, weight: .bold))
                    .foregroundColor(rank == 1 ? Palette.gold : Palette.text)
                Spacer(minLength: 4 * u)
                Text(signed(row.delta))
                    .font(.system(size: 16 * u, weight: .bold))
                    .foregroundColor(deltaColor(row.delta))
            }
            HStack(alignment: .firstTextBaseline) {
                Text(row.desc)
                    .font(.system(size: 9.6 * u))
                    .foregroundColor(Palette.muted)
                    .lineLimit(1)
                Spacer(minLength: 4 * u)
                Text(meta)
                    .font(.system(size: 9.6 * u))
                    .foregroundColor(Palette.gold)
                    .lineLimit(1)
            }
            .padding(.top, 2 * u)
            .padding(.bottom, 5 * u)

            if entries.isEmpty {
                Text("本局无得分往来")
                    .font(.system(size: 9.4 * u))
                    .foregroundColor(Palette.muted)
                    .padding(.vertical, 2 * u)
            } else {
                DetailEntriesView(entries: entries, row: row, rows: rows,
                                  state: state, u: u)
            }
        }
        .padding(.horizontal, 11 * u)
        .padding(.vertical, 10 * u)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(ResultCardBackground(mine: row.seat == state.me.seat, detail: true, u: u))
    }
}

private struct DetailEntriesView: View {
    let entries: [LedgerEntry]
    let row: SettleRow
    let rows: [SettleRow]
    let state: GameState
    let u: CGFloat

    var body: some View {
        VStack(alignment: .leading, spacing: 4 * u) {
            ForEach(Array(entries.enumerated()), id: \.offset) { _, e in
                DetailEntryRow(entry: e, row: row, rows: rows, state: state, u: u)
            }
        }
        .padding(.bottom, 2 * u)
    }
}

private struct DetailEntryRow: View {
    let entry: LedgerEntry
    let row: SettleRow
    let rows: [SettleRow]
    let state: GameState
    let u: CGFloat

    var body: some View {
        let incoming = entry.to == row.seat
        let pts = incoming ? entry.points : -entry.points
        let other = incoming ? entry.from : entry.to
        let who = (incoming ? "来自 " : "给 ") + state.seatLabel(other, rows: rows, mySeat: state.me.seat)
        HStack(alignment: .firstTextBaseline, spacing: 0) {
            Text(signed(pts))
                .font(.system(size: 9.8 * u, weight: .bold))
                .foregroundColor(pts >= 0 ? Palette.positive : Palette.negative)
                .frame(width: 42 * u, alignment: .leading)
            Text("\(who) · \(entry.reason)")
                .font(.system(size: 9.4 * u))
                .foregroundColor(Palette.muted)
                .lineLimit(1)
                .minimumScaleFactor(0.75)
        }
    }
}

// MARK: - 终局牌桌回看

struct SettlementTableReviewOverlay: View {
    let onReturn: () -> Void

    var body: some View {
        GeometryReader { geo in
            let w = max(1, geo.size.width)
            let h = max(1, geo.size.height)
            let u = w / 400
            let dh = h / u
            ZStack {
                Color.clear
                Button(action: onReturn) {
                    Text("返回结算")
                        .font(.system(size: 12 * u, weight: .bold))
                        .foregroundColor(Palette.gold)
                        .frame(width: 120 * u, height: 30 * u)
                        .background(Capsule().fill(Color(hex: 0x123526, alpha: 0.8)))
                        .overlay(Capsule().stroke(Color(hex: 0xE8C477, alpha: 0.8), lineWidth: 1.3 * u))
                }
                .buttonStyle(.plain)
                .position(x: w / 2, y: (dh - 57) * u)
                .accessibilityIdentifier("review.back")
            }
            .frame(width: w, height: h)
        }
    }
}

// MARK: - 通用按钮 / 文本辅助

func signed(_ n: Int) -> String { n >= 0 ? "+\(n)" : "\(n)" }

func deltaColor(_ n: Int) -> Color {
    n > 0 ? Palette.positive : (n < 0 ? Palette.negative : Palette.muted)
}

struct OutlinePillButton: View {
    let title: String
    let u: CGFloat
    let height: CGFloat
    var filled = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: (height >= 40 ? 15 : 12.5) * u, weight: .bold))
                .foregroundColor(Palette.gold)
                .frame(maxWidth: .infinity)
                .frame(height: height * u)
                .background(
                    RoundedRectangle(cornerRadius: (height >= 40 ? 10 : 16) * u, style: .continuous)
                        .fill(filled ? Color(hex: 0x184A36) : Color(hex: 0x204435, alpha: 0.60))
                )
                .overlay(
                    RoundedRectangle(cornerRadius: (height >= 40 ? 10 : 16) * u, style: .continuous)
                        .stroke(Palette.gold, lineWidth: (filled ? 1.4 : 1.3) * u)
                )
        }
        .buttonStyle(.plain)
    }
}

struct GoldPillButton: View {
    let title: String
    let u: CGFloat
    let height: CGFloat
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: 16 * u, weight: .bold))
                .foregroundColor(Color(hex: 0x1E2A1D))
                .frame(maxWidth: .infinity)
                .frame(height: height * u)
                .background(
                    RoundedRectangle(cornerRadius: 10 * u, style: .continuous)
                        .fill(LinearGradient(colors: [Color(hex: 0xF4D489), Color(hex: 0xD8A94D)],
                                             startPoint: .top, endPoint: .bottom))
                )
                .overlay(
                    RoundedRectangle(cornerRadius: 10 * u, style: .continuous)
                        .stroke(Color(hex: 0xFFFFE7A8), lineWidth: 1.4 * u)
                )
                .shadow(color: Color.black.opacity(0.3), radius: 5 * u, x: 0, y: 3 * u)
        }
        .buttonStyle(.plain)
    }
}

/// 结算面板统一样式：深绿底、金边、投影。
struct SettlementPanelModifier: ViewModifier {
    let u: CGFloat

    func body(content: Content) -> some View {
        content
            .background(
                RoundedRectangle(cornerRadius: 20 * u, style: .continuous)
                    .fill(Palette.panel.opacity(0.97))
            )
            .overlay(
                RoundedRectangle(cornerRadius: 20 * u, style: .continuous)
                    .stroke(Palette.gold, lineWidth: 1.9 * u)
            )
            .shadow(color: Color.black.opacity(0.45), radius: 18 * u, x: 0, y: 10 * u)
    }
}

extension View {
    func settlementPanel(u: CGFloat) -> some View {
        modifier(SettlementPanelModifier(u: u))
    }
}
