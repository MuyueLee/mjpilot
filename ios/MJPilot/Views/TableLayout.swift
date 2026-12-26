//
//  TableLayout.swift — 牌桌的纯布局几何（400 设计单位宽，u = 安全区宽 / 400）。
//
//  公式对齐 Android GameView 的实测坐标：自己手牌放大为 27.2×36.27u 单行、其他三家
//  25×33.33u 旋转排列、底部锚点 DH-118、中央毛毡/牌河随可用高度自适应。
//  本文件只算坐标与命中区域，不绘制、不含规则。
//
import Foundation
import CoreGraphics

struct TileSlot: Equatable {
    let tile: Int
    let index: Int      // 自己手牌下标（用于点击）；非自己手牌为 -1
    let face: Bool      // true=牌面，false=牌背
    let win: Bool       // 胡牌张
    let drawn: Bool     // 刚摸的牌
}

enum TableHit: Equatable {
    case home
    case manage
    case hand(index: Int, tile: Int)
    case action(String)          // win / pung / kong_direct / pass / __kong__
    case miss(Int)
    case exchangeConfirm
    case kong(kind: String, tile: Int)
}

struct TableMetrics {
    // 画布
    let u: CGFloat
    let dh: CGFloat

    // 固定牌张常量（设计单位）
    static let W: CGFloat = 400
    static let tileW: CGFloat = 25
    static let tileH: CGFloat = 25 * 4 / 3
    static let tileGap: CGFloat = 1.6
    static let groupGap: CGFloat = 3.5
    static let meldGap: CGFloat = 4
    static let lineGap: CGFloat = 2
    static let drawnGap: CGFloat = 6.4
    static let winGap: CGFloat = 4
    static let ownTileW: CGFloat = 27.2
    static let ownTileH: CGFloat = 27.2 * 4 / 3
    static let ownGap: CGFloat = 0.8
    static let ownSpan: CGFloat = 400
    static let sideTop: CGFloat = 188
    static let topHandY: CGFloat = 130
    static let topSpan: CGFloat = 260

    // 动态布局
    let handTop: CGFloat
    let meldTop: CGFloat
    let actionBottom: CGFloat
    let actionTop: CGFloat
    let statusY: CGFloat
    let sideBottom: CGFloat
    let matTop: CGFloat
    let matBottom: CGFloat
    let centerY: CGFloat

    init(state st: GameState, dh: CGFloat, u: CGFloat) {
        self.u = u
        self.dh = dh

        let ownHandDepth = Self.ownTileH
        let ownMelds = st.player(0)?.melds ?? []
        let ownMeldBlock = Self.meldDepth(
            Self.packMelds(ownMelds, span: Self.ownSpan, tw: Self.ownTileW,
                           th: Self.ownTileH, gap: Self.tileGap),
            th: Self.ownTileH)

        let ht = dh - 118
        self.handTop = ht
        let ownInnerTop = ht + Self.ownTileH - ownHandDepth
        let mt = ownInnerTop - (ownMeldBlock > 0 ? Self.meldGap : 0) - ownMeldBlock
        self.meldTop = mt
        let ab = mt - 8
        self.actionBottom = ab
        let at = ab - 40
        self.actionTop = at
        let sy = at - 18
        self.statusY = sy
        let sb = sy - 18
        self.sideBottom = sb

        let top = st.player(2)
        let topSlots = Self.otherHandSlots(top)
        let topHandDepth = Self.handDepth(Self.layoutSlots(topSlots, span: Self.topSpan))
        let topMeldDepth = Self.meldDepth(Self.packMelds(top?.melds ?? [], span: Self.topSpan))
        let topBlockBottom = Self.topHandY + topHandDepth + (topMeldDepth > 0 ? Self.meldGap + topMeldDepth : 0)
        self.matTop = max(240, topBlockBottom + 4)

        var mb = min(dh * 0.68, sy - 26)
        if mb < 360 { mb = max(330, sy - 20) }
        self.matBottom = mb
        self.centerY = (self.matTop + mb) / 2
    }

    // MARK: - 手牌槽位

    static func ownHandSlots(_ st: GameState) -> [TileSlot] {
        var out: [TileSlot] = []
        for (i, t) in st.hand.enumerated() {
            out.append(TileSlot(tile: t, index: i, face: true, win: false, drawn: false))
        }
        if st.drawn >= 0 {
            out.append(TileSlot(tile: st.drawn, index: st.hand.count, face: true, win: false, drawn: true))
        }
        let p0 = st.mePlayer
        if p0.won {
            let wt = p0.winTile
            if (0..<27).contains(wt) {
                out.append(TileSlot(tile: wt, index: -1, face: true, win: true, drawn: false))
            }
        }
        return out
    }

    static func otherHandSlots(_ pl: PlayerInfo?) -> [TileSlot] {
        guard let pl else { return [] }
        var out: [TileSlot] = []
        for _ in 0..<max(0, pl.handCount) {
            out.append(TileSlot(tile: 0, index: -1, face: false, win: false, drawn: false))
        }
        if pl.won, (0..<27).contains(pl.winTile) {
            out.append(TileSlot(tile: pl.winTile, index: -1, face: true, win: true, drawn: false))
        }
        return out
    }

    static func baseGapBefore(_ s: TileSlot) -> CGFloat {
        tileGap + (s.drawn ? drawnGap : 0) + (s.win ? winGap : 0)
    }

    static func slotsWidth(_ slots: [TileSlot], from: Int, to: Int) -> CGFloat {
        guard to > from else { return 0 }
        var w = tileW
        if to - from > 1 {
            for i in (from + 1)..<to { w += baseGapBefore(slots[i]) + tileW }
        }
        return w
    }

    /// 自动换行：尽量少行、行内均衡；摸牌/胡牌张额外间距也计入宽度。
    static func layoutSlots(_ slots: [TileSlot], span: CGFloat) -> [[TileSlot]] {
        let total = slots.count
        guard total > 0 else { return [] }
        var per = total
        for nLines in 1...total {
            let candidate = (total + nLines - 1) / nLines
            var ok = true
            for li in 0..<nLines {
                let from = li * candidate
                let to = min(total, from + candidate)
                if from < to && slotsWidth(slots, from: from, to: to) > span + 0.001 {
                    ok = false
                    break
                }
            }
            if ok { per = candidate; break }
        }
        var lines: [[TileSlot]] = []
        var from = 0
        while from < total {
            let to = min(total, from + per)
            lines.append(Array(slots[from..<to]))
            from += per
        }
        return lines
    }

    static func handDepth(_ lines: [[TileSlot]], th: CGFloat = tileH) -> CGFloat {
        guard !lines.isEmpty else { return 0 }
        return CGFloat(lines.count) * th + CGFloat(lines.count - 1) * lineGap
    }

    // MARK: - 副露几何

    static func meldGroupWidth(_ kind: String, tw: CGFloat = tileW, th: CGFloat = tileH,
                               gap: CGFloat = tileGap) -> CGFloat {
        switch kind {
        case "pung": return 3 * tw + 2 * gap
        case "kong_add": return 3 * tw + 2 * gap
        case "kong_direct": return 3 * tw + th + 3 * gap
        default: return 4 * tw + 3 * gap   // kong_an / 未知按四张
        }
    }

    static func meldLinesWidth(_ line: [MeldInfo], tw: CGFloat = tileW, th: CGFloat = tileH,
                               gap: CGFloat = tileGap) -> CGFloat {
        guard !line.isEmpty else { return 0 }
        var w: CGFloat = 0
        for (i, m) in line.enumerated() {
            w += meldGroupWidth(m.kind, tw: tw, th: th, gap: gap)
            if i < line.count - 1 { w += groupGap }
        }
        return w
    }

    static func packMelds(_ melds: [MeldInfo], span: CGFloat, tw: CGFloat = tileW,
                          th: CGFloat = tileH, gap: CGFloat = tileGap) -> [[MeldInfo]] {
        var lines: [[MeldInfo]] = []
        var cur: [MeldInfo] = []
        var w: CGFloat = 0
        for m in melds {
            let gw = meldGroupWidth(m.kind, tw: tw, th: th, gap: gap)
            let add = cur.isEmpty ? gw : groupGap + gw
            if !cur.isEmpty && w + add > span + 0.001 {
                lines.append(cur)
                cur = []
                w = gw
            } else {
                w += add
            }
            cur.append(m)
        }
        if !cur.isEmpty { lines.append(cur) }
        return lines
    }

    static func meldDepth(_ lines: [[MeldInfo]], th: CGFloat = tileH) -> CGFloat {
        guard !lines.isEmpty else { return 0 }
        return CGFloat(lines.count) * th + CGFloat(lines.count - 1) * lineGap
    }

    // MARK: - 定缺 / 换三张手牌布局

    static func missHandTileW(_ total: Int) -> CGFloat {
        let rows = total <= 7 ? 1 : 2
        let perRow = max(1, (total + rows - 1) / rows)
        let gap: CGFloat = 2
        return min(40, (380 - gap * CGFloat(perRow - 1)) / CGFloat(perRow))
    }

    static func missHandTopY(_ total: Int, dh: CGFloat) -> CGFloat {
        let rows = total <= 7 ? 1 : 2
        let th = missHandTileW(total) * 4 / 3
        let blockH = CGFloat(rows) * th + CGFloat(rows - 1) * 3
        return dh - 38 - blockH
    }

    static func handCutY(_ st: GameState, metrics m: TableMetrics) -> CGFloat {
        let total = st.hand.count + (st.drawn >= 0 ? 1 : 0)
        var cutY = m.handTop - 6
        if total > 0 { cutY = min(cutY, missHandTopY(total, dh: m.dh) - 9) }
        return cutY
    }

    /// 手牌/新摸牌槽位 → 牌 id；越界返回 -1。
    static func handTileAt(_ st: GameState, index: Int) -> Int {
        let n = st.hand.count
        let total = n + (st.drawn >= 0 ? 1 : 0)
        guard index >= 0, index < total else { return -1 }
        if st.drawn >= 0 && index == total - 1 { return st.drawn }
        return st.hand[index]
    }

    // MARK: - 按钮/面板命中区域（设计坐标）

    static func actionRects(_ options: [String], metrics m: TableMetrics) -> [(String, CGRect)] {
        guard !options.isEmpty else { return [] }
        let bw: CGFloat = 62, winBw: CGFloat = 78, bh: CGFloat = 38, gap: CGFloat = 10
        let total = options.reduce(CGFloat(0)) { $0 + ($1 == "win" ? winBw : bw) }
            + CGFloat(options.count - 1) * gap
        var x = 200 - total / 2
        var out: [(String, CGRect)] = []
        for k in options {
            let w = k == "win" ? winBw : bw
            out.append((k, CGRect(x: x, y: m.actionTop, width: w, height: bh)))
            x += w + gap
        }
        return out
    }

    static func missOverlayTop(dh: CGFloat) -> CGFloat { max(120, (dh - 250) / 2) }
    static func exchangeOverlayTop(dh: CGFloat) -> CGFloat { max(120, (dh - 206) / 2) }

    static func missRects(dh: CGFloat) -> [(Int, CGRect)] {
        let top = missOverlayTop(dh: dh)
        let bw: CGFloat = 94, bh: CGFloat = 98, gap: CGFloat = 8
        let x0 = 200 - (bw * 3 + gap * 2) / 2
        return (0..<3).map { s in
            (s, CGRect(x: x0 + CGFloat(s) * (bw + gap), y: top + 78, width: bw, height: bh))
        }
    }

    static func exchangeConfirmRect(dh: CGFloat) -> CGRect {
        let top = exchangeOverlayTop(dh: dh)
        return CGRect(x: 128, y: top + 112, width: 144, height: 42)
    }

    static func kongPanelRect(count: Int, dh: CGFloat) -> (top: CGFloat, bottom: CGFloat) {
        let cols = min(4, max(1, count))
        let rows = (count + 3) / 4
        let top = max(100, (dh - (120 + CGFloat(rows) * 74)) / 2)
        let bottom = top + 100 + CGFloat(rows) * 74
        _ = cols
        return (top, bottom)
    }

    static func kongRects(kongs: [KongOption], dh: CGFloat) -> [(KongOption, CGRect)] {
        guard !kongs.isEmpty else { return [] }
        let cols = min(4, max(1, kongs.count))
        let tw: CGFloat = 36, th: CGFloat = 48, gap: CGFloat = 10
        let top = kongPanelRect(count: kongs.count, dh: dh).top
        let width = CGFloat(cols) * tw + CGFloat(cols - 1) * gap
        return kongs.enumerated().map { (i, k) in
            let col = i % 4, row = i / 4
            let x = 200 - width / 2 + CGFloat(col) * (tw + gap)
            let y = top + 64 + CGFloat(row) * 74
            return (k, CGRect(x: x, y: y, width: tw, height: th))
        }
    }

    /// 自己正常手牌（含摸牌/胡牌张）的矩形；选中牌上浮 8u。
    static func ownHandRects(_ st: GameState, selected: Int?) -> [(index: Int, tile: Int, rect: CGRect)] {
        let slots = ownHandSlots(st)
        guard !slots.isEmpty else { return [] }
        var total = ownTileW
        for i in 1..<slots.count {
            total += ownGap + (slots[i].drawn ? drawnGap : 0) + (slots[i].win ? winGap : 0) + ownTileW
        }
        var x = 200 - total / 2
        let y = 0.0 // 占位：由调用方用 handTop 替换
        var out: [(Int, Int, CGRect)] = []
        for (k, s) in slots.enumerated() {
            if k > 0 {
                x += ownGap + (s.drawn ? drawnGap : 0) + (s.win ? winGap : 0)
            }
            let ty = y - (selected == s.index && s.index >= 0 ? 8 : 0)
            if s.index >= 0 {
                out.append((s.index, s.tile, CGRect(x: x, y: ty, width: ownTileW, height: ownTileH)))
            }
            x += ownTileW
        }
        return out
    }

    /// 定缺/换三张时放大两行手牌矩形（按下标）。
    static func missHandRects(_ st: GameState, dh: CGFloat) -> [(index: Int, tile: Int, rect: CGRect)] {
        let total = st.hand.count + (st.drawn >= 0 ? 1 : 0)
        guard total > 0 else { return [] }
        let gap: CGFloat = 2, rowGap: CGFloat = 3
        let tw = missHandTileW(total)
        let th = tw * 4 / 3
        let rows = total <= 7 ? 1 : 2
        let perRow = (total + rows - 1) / rows
        let top = missHandTopY(total, dh: dh)
        var out: [(Int, Int, CGRect)] = []
        for r in 0..<rows {
            let from = r * perRow
            let count = min(perRow, total - from)
            if count <= 0 { continue }
            let rowW = CGFloat(count) * tw + CGFloat(count - 1) * gap
            var x = (400 - rowW) / 2
            let y = top + CGFloat(r) * (th + rowGap)
            for k in 0..<count {
                let i = from + k
                let id = handTileAt(st, index: i)
                out.append((i, id, CGRect(x: x, y: y, width: tw, height: th)))
                x += tw + gap
            }
        }
        return out
    }
}

/// 点击命中：按 Android 的命中顺序（后添加者优先）返回最上层目标。
enum TableHitLayout {
    static func hit(at p: CGPoint, state st: GameState, metrics m: TableMetrics,
                    selectedIndex: Int?, exchangePicks: [Int], kongChooser: Bool) -> TableHit? {
        guard !st.settled else { return nil }
        let hits = allHits(state: st, metrics: m, selectedIndex: selectedIndex,
                           exchangePicks: exchangePicks, kongChooser: kongChooser)
        for h in hits.reversed() {
            switch h {
            case .home:
                if CGRect(x: 8, y: 5, width: 54, height: 24).contains(p) { return h }
            case .manage:
                if CGRect(x: 326, y: 5, width: 66, height: 24).contains(p) { return h }
            case .hand:
                if let r = handRect(h, state: st, metrics: m, selectedIndex: selectedIndex,
                                    exchangePicks: exchangePicks) {
                    if r.contains(p) { return h }
                }
            case let .action(k):
                if let r = TableMetrics.actionRects(options(st), metrics: m).first(where: { $0.0 == k })?.1,
                   r.contains(p) { return h }
            case let .miss(s):
                if let r = TableMetrics.missRects(dh: m.dh).first(where: { $0.0 == s })?.1,
                   r.contains(p) { return h }
            case .exchangeConfirm:
                if TableMetrics.exchangeConfirmRect(dh: m.dh).contains(p) { return h }
            case .kong:
                let rects = TableMetrics.kongRects(kongs: st.kongs, dh: m.dh)
                if let r = rects.first(where: { item in
                    if case let .kong(kind, tile) = h { return item.0.kind == kind && item.0.tile == tile }
                    return false
                })?.1, r.contains(p) { return h }
            }
        }
        return nil
    }

    private static func options(_ st: GameState) -> [String] {
        if !st.responseOptions.isEmpty { return st.responseOptions }
        return st.selfOptions
    }

    private static func handRect(_ h: TableHit, state st: GameState, metrics m: TableMetrics,
                                 selectedIndex: Int?, exchangePicks: [Int]) -> CGRect? {
        guard case let .hand(index, _) = h else { return nil }
        if st.isExchangeTurn {
            return TableMetrics.missHandRects(st, dh: m.dh).first(where: { $0.index == index })?.rect
        }
        return TableMetrics.ownHandRects(st, selected: selectedIndex).first(where: { $0.index == index })?.rect
            .offsetBy(dx: 0, dy: m.handTop)
    }

    private static func allHits(state st: GameState, metrics m: TableMetrics,
                                selectedIndex: Int?, exchangePicks: [Int],
                                kongChooser: Bool) -> [TableHit] {
        var hits: [TableHit] = []
        if st.isExchangeTurn {
            for (i, _, _) in TableMetrics.missHandRects(st, dh: m.dh) {
                hits.append(.hand(index: i, tile: TableMetrics.handTileAt(st, index: i)))
            }
            let tiles = exchangePicks.compactMap { TableMetrics.handTileAt(st, index: $0) }
            if tiles.count == 3, let first = tiles.first, tiles.allSatisfy({ $0 / 9 == first / 9 }) {
                hits.append(.exchangeConfirm)
            }
            return hits
        }
        if st.isMissTurn {
            for (s, _) in TableMetrics.missRects(dh: m.dh) { hits.append(.miss(s)) }
            return hits
        }
        if kongChooser {
            for k in st.kongs { hits.append(.kong(kind: k.kind, tile: k.tile)) }
            return hits
        }
        // 顶栏（先加，优先级低于手牌/动作）
        hits.append(.home)
        // 已胡后 ai_only 由 ai_step 自动推进，托管开关无意义：不提供命中（避免误以为可切托管）。
        if !st.over && !st.aiOnly { hits.append(.manage) }
        // 动作按钮
        for (k, _) in TableMetrics.actionRects(options(st), metrics: m) {
            hits.append(.action(k))
        }
        // 手牌
        if st.isOwnPlayTurn {
            for (idx, tile, rect) in TableMetrics.ownHandRects(st, selected: selectedIndex) {
                hits.append(.hand(index: idx, tile: tile))
                _ = rect
            }
        }
        return hits
    }
}
