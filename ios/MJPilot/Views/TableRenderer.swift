//
//  TableRenderer.swift — 牌桌 Canvas 绘制（纯展示；不含规则/计分/AI）。
//
//  设计坐标：400 宽 × dh 高，u = 视图宽 / 400。坐标、颜色、字号按 Android GameView
//  的实测值移植；绘制内容全部来自 GameState（mobile-view/v1）与视图本地选择态。
//
import Foundation
import SwiftUI
import CoreGraphics

struct TableRenderer {
    let state: GameState
    let metrics: TableMetrics
    let selectedIndex: Int?
    let exchangePicks: [Int]
    let windowRemaining: Double?
    let managed: Bool
    let reviewing: Bool
    let kongChooser: Bool
    let pulse: Int

    private var u: CGFloat { metrics.u }
    private var dh: CGFloat { metrics.dh }

    // MARK: - 基础绘制辅助

    private func drect(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> CGRect {
        CGRect(x: x * u, y: y * u, width: w * u, height: h * u)
    }

    private func fillRRect(_ ctx: inout DrawContext, _ x: CGFloat, _ y: CGFloat,
                           _ w: CGFloat, _ h: CGFloat, _ radius: CGFloat, _ color: Color) {
        ctx.fill(Path(roundedRect: drect(x, y, w, h), cornerRadius: radius * u), with: .color(color))
    }

    private func strokeRRect(_ ctx: inout DrawContext, _ x: CGFloat, _ y: CGFloat,
                             _ w: CGFloat, _ h: CGFloat, _ radius: CGFloat,
                             _ color: Color, _ lineWidth: CGFloat) {
        ctx.stroke(Path(roundedRect: drect(x, y, w, h), cornerRadius: radius * u),
                   with: .color(color), lineWidth: lineWidth * u)
    }

    private func fillCircle(_ ctx: inout DrawContext, _ cx: CGFloat, _ cy: CGFloat,
                            _ r: CGFloat, _ color: Color) {
        ctx.fill(Path(ellipseIn: drect(cx - r, cy - r, r * 2, r * 2)), with: .color(color))
    }

    private func strokeCircle(_ ctx: inout DrawContext, _ cx: CGFloat, _ cy: CGFloat,
                              _ r: CGFloat, _ color: Color, _ lineWidth: CGFloat) {
        ctx.stroke(Path(ellipseIn: drect(cx - r, cy - r, r * 2, r * 2)),
                   with: .color(color), lineWidth: lineWidth * u)
    }

    private func drawTile(_ ctx: inout DrawContext, _ id: Int, _ x: CGFloat, _ y: CGFloat,
                          _ w: CGFloat, _ h: CGFloat, shadow: Bool = false,
                          selected: Bool = false, drawn: Bool = false, winning: Bool = false) {
        var style = TileStyle()
        style.shadow = shadow
        style.selected = selected
        style.drawn = drawn
        style.winning = winning
        TileArt.draw(tile: id, rect: drect(x, y, w, h), in: &ctx, u: u, style: style)
    }

    private func drawBack(_ ctx: inout DrawContext, _ x: CGFloat, _ y: CGFloat,
                          _ w: CGFloat, _ h: CGFloat, shadow: Bool = false) {
        TileArt.drawBack(rect: drect(x, y, w, h), in: &ctx, u: u, shadow: shadow)
    }

    private func label(for kind: String) -> String {
        switch kind {
        case "win": return state.hasHumanWindow ? "胡·点炮" : "胡·自摸"
        case "pung": return "碰"
        case "kong_direct", "__kong__", "kong_an", "kong_add": return "杠"
        case "pass": return "过"
        default: return kind
        }
    }

    // MARK: - 入口

    func draw(_ ctx: inout DrawContext) {
        drawBackground(&ctx)
        drawHeader(&ctx)
        let win = state.settled ? nil : state.window
        for s in [2, 3, 1] { drawSeat(&ctx, seat: s, win: win) }
        drawCenter(&ctx, win: win)
        drawOwnArea(&ctx)

        if state.isExchangeTurn {
            drawExchangeOverlay(&ctx)
        } else if state.isMissTurn {
            drawMissOverlay(&ctx)
        } else if kongChooser {
            drawKongChooser(&ctx)
        }
        if let win, !state.settled {
            drawWindowCountdown(&ctx, win)
        }
    }

    // MARK: - 背景

    private func drawBackground(_ ctx: inout DrawContext) {
        let full = CGRect(x: 0, y: 0, width: 400 * u, height: dh * u)
        ctx.fill(Path(full), with: .linearGradient(
            Gradient(colors: [Palette.bgTop, Palette.bgMid, Palette.bgBottom]),
            startPoint: CGPoint(x: 0, y: 0), endPoint: CGPoint(x: 0, y: dh * u)))
        ctx.fill(Path(full), with: .radialGradient(
            Gradient(colors: [Palette.glow.opacity(0.20), Palette.glow.opacity(0.0)]),
            center: CGPoint(x: 200 * u, y: dh * 0.42 * u),
            startRadius: 0, endRadius: max(400, dh) * 0.62 * u))

        // 菱形暗纹
        var pattern = Path()
        var i = -8
        while i < 26 {
            let x = CGFloat(i) * 44
            pattern.move(to: CGPoint(x: x * u, y: 0))
            pattern.addLine(to: CGPoint(x: (x + dh * 0.7) * u, y: dh * u))
            pattern.move(to: CGPoint(x: x * u, y: 0))
            pattern.addLine(to: CGPoint(x: (x - dh * 0.7) * u, y: dh * u))
            i += 1
        }
        ctx.stroke(pattern, with: .color(Color(hex: 0xE8C477, alpha: 0.07)), lineWidth: 0.6 * u)

        // 四角金线
        var corners = Path()
        let m: CGFloat = 7, len: CGFloat = 26
        for (cx, cy, dx, dy) in [(m, m, 1.0, 1.0), (400 - m, m, -1.0, 1.0),
                                 (m, dh - m, 1.0, -1.0), (400 - m, dh - m, -1.0, -1.0)] {
            corners.move(to: CGPoint(x: cx * u, y: cy * u))
            corners.addLine(to: CGPoint(x: (cx + dx * len) * u, y: cy * u))
            corners.move(to: CGPoint(x: cx * u, y: cy * u))
            corners.addLine(to: CGPoint(x: cx * u, y: (cy + dy * len) * u))
        }
        ctx.stroke(corners, with: .color(Color(hex: 0xD9B470, alpha: 0.33)), lineWidth: 1.3 * u)
    }

    // MARK: - 顶栏

    private func drawHeader(_ ctx: inout DrawContext) {
        let tx = CanvasText(context: ctx, u: u)
        ctx.fill(Path(drect(0, 0, 400, 34)), with: .color(Palette.header))
        ctx.fill(Path(drect(0, 33.4, 400, 0.8)), with: .color(Color(hex: 0xE8C477, alpha: 0.20)))

        // 左：大厅
        fillRRect(&ctx, 8, 5, 54, 24, 12, Color(hex: 0x204435, alpha: 0.60))
        strokeRRect(&ctx, 8, 5, 54, 24, 12, Color(hex: 0xE8C477, alpha: 0.40), 1.1)
        tx.centered("大厅", 35, 17, size: 11, color: Palette.gold, weight: .semibold)

        // 右：托管
        let on = managed
        fillRRect(&ctx, 326, 5, 66, 24, 12, on ? Palette.gold : Color(hex: 0x204435, alpha: 0.60))
        strokeRRect(&ctx, 326, 5, 66, 24, 12, on ? Palette.goldLight : Color(hex: 0xE8C477, alpha: 0.40), 1.1)
        tx.centered(on ? "托管中" : "托管", 359, 17, size: 11,
                    color: on ? Color(hex: 0x173526) : Palette.gold, weight: .semibold)

        tx.centered(state.displayRoundWall, 200, 17, size: 12.5,
                    color: Palette.goldPale, weight: .semibold)
    }

    // MARK: - 头像 / 座位徽章

    private func avatarColors(_ seat: Int) -> [Color] {
        switch seat {
        case 0: return [Color(hex: 0xE2B35A), Color(hex: 0x94621A)]
        case 1: return [Color(hex: 0x6D9BD8), Color(hex: 0x2E5A92)]
        case 2: return [Color(hex: 0xB56CC7), Color(hex: 0x6D3B82)]
        default: return [Color(hex: 0x55AD83), Color(hex: 0x1F6847)]
        }
    }

    private func drawAvatar(_ ctx: inout DrawContext, seat: Int, cx: CGFloat, cy: CGFloat,
                            r: CGFloat, active: Bool, dealer: Bool) {
        let colors = avatarColors(seat)
        let circle = Path(ellipseIn: drect(cx - r, cy - r, r * 2, r * 2))
        ctx.fill(circle, with: .linearGradient(
            Gradient(colors: colors),
            startPoint: CGPoint(x: (cx - r) * u, y: (cy - r) * u),
            endPoint: CGPoint(x: (cx + r) * u, y: (cy + r) * u)))
        if let icon = state.player(seat)?.avatar, !icon.isEmpty {
            CanvasText(context: ctx, u: u).centered(icon, cx, cy, size: r * 1.44)
        } else {
            // 头部与肩膀剪影
            ctx.drawLayer { layer in
                layer.clip(to: Path(ellipseIn: drect(cx - r, cy - r, r * 2, r * 2)))
                var l = layer
                fillCircle(&l, cx, cy - r * 0.22, r * 0.30, Color(hex: 0xFFF4DA, alpha: 0.91))
                l.fill(Path(ellipseIn: drect(cx - r * 0.72, cy + r * 0.18, r * 1.44, r * 1.27)),
                       with: .color(Color(hex: 0xFFF4DA, alpha: 0.91)))
            }
        }
        if active {
            strokeCircle(&ctx, cx, cy, r + 1.5, Color(hex: 0xFFE08A, alpha: 0.33), 5.5)
        }
        strokeCircle(&ctx, cx, cy, r, active ? Color(hex: 0xF2CB78) : Color(hex: 0xB48A4B, alpha: 0.8),
                     active ? 2.4 : 1.6)
        if dealer {
            let bx = cx - r * 0.78, by = cy - r * 0.72
            fillCircle(&ctx, bx, by, 8.4, Palette.gold)
            CanvasText(context: ctx, u: u).centered("庄", bx, by + 0.3, size: 10.5,
                                                    color: Color(hex: 0x1C2C1C), weight: .bold)
        }
    }

    private func drawDiscardHalo(_ ctx: inout DrawContext, _ cx: CGFloat, _ cy: CGFloat, _ r: CGFloat) {
        fillCircle(&ctx, cx, cy, r + 7, Color(hex: 0xFFD76A, alpha: 0.19))
        strokeCircle(&ctx, cx, cy, r + 3.6, Palette.goldHot, 2.6)
    }

    private func isLastDiscarder(_ seat: Int) -> Bool {
        guard !state.settled, let ld = state.lastDiscard else { return false }
        return ld.tile >= 0 && ld.tile < 27 && ld.seat == seat
    }

    private func drawScore(_ ctx: inout DrawContext, _ cx: CGFloat, _ cy: CGFloat, _ score: Int) {
        let s = (score > 0 ? "+" : "") + String(score)
        let color: Color = score > 0 ? Palette.gold : (score < 0 ? Palette.negative : Palette.muted)
        let w = CGFloat(s.count) * 6.3 + 12
        fillRRect(&ctx, cx - w / 2, cy - 8, w, 16, 8, Color.black.opacity(0.4))
        CanvasText(context: ctx, u: u).centered(s, cx, cy, size: 10.5, color: color, weight: .bold)
    }

    private func drawSeatBadge(_ ctx: inout DrawContext, _ seat: Int, _ pl: PlayerInfo) {
        let s: String
        let bg: Color
        let fg: Color
        if pl.won {
            let selfdraw = pl.winFrom < 0
            if pl.missing >= 0 && pl.missing < 3 {
                s = "缺" + Suit.cn[pl.missing] + "·已胡"
            } else {
                s = "已胡·" + (selfdraw ? "自摸" : "点炮")
            }
            bg = selfdraw ? Palette.seatBadgeWin : Color(hex: 0x8A3E1F, alpha: 0.8)
            fg = Palette.seatBadgeWinText
        } else if pl.missing >= 0 && pl.missing < 3 {
            s = "缺" + Suit.cn[pl.missing]; bg = Palette.seatBadgeBlue; fg = Palette.seatBadgeBlueText
        } else {
            return
        }
        let size: CGFloat = 14
        let hw = (CGFloat(s.count) * size + size * 1.1) / 2
        let hh = size * 0.86
        let cx: CGFloat, cy: CGFloat
        switch seat {
        case 2:
            cx = 200 + 22 + 6 + hw; cy = 74
        case 3:
            cx = 44; cy = 132 - 22 - 4 - hh
        case 1:
            cx = 356; cy = 132 - 22 - 4 - hh
        default:
            cx = 24 + 13.5 + 6 + hw; cy = metrics.statusY
        }
        fillRRect(&ctx, cx - hw, cy - hh, hw * 2, hh * 2, hh, bg)
        strokeRRect(&ctx, cx - hw, cy - hh, hw * 2, hh * 2, hh, Color(hex: 0xE8C477, alpha: 0.8), 1.2)
        CanvasText(context: ctx, u: u).centered(s, cx, cy, size: size, color: fg, weight: .bold)
    }

    // MARK: - 其他三家

    private func drawSeat(_ ctx: inout DrawContext, seat: Int, win: WindowInfo?) {
        guard let pl = state.player(seat) else { return }
        var active = !state.over && state.turn == seat
        if let win, win.from == seat { active = true }
        let dealer = state.dealer == seat
        let ax: CGFloat = seat == 2 ? 200 : (seat == 3 ? 44 : 356)
        let ay: CGFloat = seat == 2 ? 74 : 132
        let lastDis = isLastDiscarder(seat)
        if lastDis { drawDiscardHalo(&ctx, ax, ay, 22) }
        drawAvatar(&ctx, seat: seat, cx: ax, cy: ay, r: 22, active: active, dealer: dealer)
        drawSeatBadge(&ctx, seat, pl)
        CanvasText(context: ctx, u: u).centered(pl.nick, ax, seat == 2 ? 103 : 161,
                                               size: 12, color: lastDis ? Palette.gold : Palette.text,
                                               weight: .semibold)
        drawScore(&ctx, ax, seat == 2 ? 119 : 177, pl.score)

        let span = seat == 2 ? TableMetrics.topSpan : max(60, metrics.sideBottom - TableMetrics.sideTop)
        let handLines = TableMetrics.layoutSlots(TableMetrics.otherHandSlots(pl), span: span)
        let hd = TableMetrics.handDepth(handLines)
        let meldLines = TableMetrics.packMelds(pl.melds, span: span)

        let anchorX: CGFloat, anchorY: CGFloat, deg: CGFloat
        if seat == 2 {
            anchorX = 200; anchorY = TableMetrics.topHandY; deg = 180
        } else if seat == 3 {
            anchorX = 4; anchorY = (TableMetrics.sideTop + metrics.sideBottom) / 2; deg = 90
        } else {
            anchorX = 396; anchorY = (TableMetrics.sideTop + metrics.sideBottom) / 2; deg = -90
        }
        ctx.drawLayer { layer in
            layer.transform = CGAffineTransform(translationX: anchorX * u, y: anchorY * u)
                .rotated(by: deg * .pi / 180)
            drawHandLocal(&layer, lines: handLines)
            drawMeldsLocal(&layer, lines: meldLines, handDepth: hd, ownerSeat: seat,
                           tw: TableMetrics.tileW, th: TableMetrics.tileH, gap: TableMetrics.tileGap)
        }
    }

    private func drawHandLocal(_ ctx: inout DrawContext, lines: [[TileSlot]]) {
        for (li, line) in lines.enumerated() {
            let w = TableMetrics.slotsWidth(line, from: 0, to: line.count)
            var x = -w / 2
            let y = -TableMetrics.tileH - CGFloat(li) * (TableMetrics.tileH + TableMetrics.lineGap)
            for (k, s) in line.enumerated() {
                if k > 0 { x += TableMetrics.baseGapBefore(s) }
                if s.win {
                    drawTile(&ctx, s.tile, x, y, TableMetrics.tileW, TableMetrics.tileH,
                             shadow: true, winning: true)
                } else if s.face {
                    drawTile(&ctx, s.tile, x, y, TableMetrics.tileW, TableMetrics.tileH, shadow: true)
                } else {
                    drawBack(&ctx, x, y, TableMetrics.tileW, TableMetrics.tileH)
                }
                x += TableMetrics.tileW
            }
        }
    }

    private func drawMeldsLocal(_ ctx: inout DrawContext, lines: [[MeldInfo]], handDepth: CGFloat,
                                ownerSeat: Int, tw: CGFloat, th: CGFloat, gap: CGFloat) {
        for (li, line) in lines.enumerated() {
            let w = TableMetrics.meldLinesWidth(line, tw: tw, th: th, gap: gap)
            var x = -w / 2
            let y = -(handDepth + TableMetrics.meldGap + th) - CGFloat(li) * (th + TableMetrics.lineGap)
            for (gi, m) in line.enumerated() {
                if gi > 0 { x += TableMetrics.groupGap }
                drawMeldGroup(&ctx, m, x: x, y: y, tw: tw, th: th, gap: gap, ownerSeat: ownerSeat,
                              backing: Palette.tileBacking)
                x += TableMetrics.meldGroupWidth(m.kind, tw: tw, th: th, gap: gap)
            }
        }
    }

    /// 副露画法：碰 3 张；暗杠 3 背 + 1 明；补杠第四张叠在第二、三张接缝上；
    /// 打杠四张正面，按来源横放一张（上家最左、对家中间、下家最右）。
    private func drawMeldGroup(_ ctx: inout DrawContext, _ m: MeldInfo, x: CGFloat, y: CGFloat,
                               tw: CGFloat, th: CGFloat, gap: CGFloat, ownerSeat: Int) {
        drawMeldGroup(&ctx, m, x: x, y: y, tw: tw, th: th, gap: gap, ownerSeat: ownerSeat,
                      backing: Palette.tileBacking)
    }

    private func drawMeldGroup(_ ctx: inout DrawContext, _ m: MeldInfo, x: CGFloat, y: CGFloat,
                               tw: CGFloat, th: CGFloat, gap: CGFloat, ownerSeat: Int,
                               backing: Color) {
        let tile = m.tile
        switch m.kind {
        case "pung":
            for k in 0..<3 { drawTile(&ctx, tile, x + CGFloat(k) * (tw + gap), y, tw, th) }
        case "kong_add":
            for k in 0..<3 { drawTile(&ctx, tile, x + CGFloat(k) * (tw + gap), y, tw, th) }
            let ox = x + 1.5 * tw + 1.5 * gap
            let rad = tw * 0.10
            fillRRect(&ctx, ox, y, tw, th, rad, backing)
            drawTile(&ctx, tile, ox, y, tw, th)
            let scale = tw / TableMetrics.tileW
            let darkW = 0.8 * scale, goldW = 1.4 * scale
            strokeRRect(&ctx, ox - darkW, y - darkW, tw + 2 * darkW, th + 2 * darkW,
                        rad + darkW, Palette.tileOutlineDark, darkW)
            strokeRRect(&ctx, ox - goldW * 0.2, y - goldW * 0.2,
                        tw + goldW * 0.4, th + goldW * 0.4, rad, Palette.gold, goldW)
        case "kong_direct":
            let from = m.from
            var sideways = -1
            if from >= 0 && from != ownerSeat {
                let rel = ((from - ownerSeat) % 4 + 4) % 4
                if rel == 1 { sideways = 3 }       // 下家 → 最右
                else if rel == 2 { sideways = 1 }  // 对家 → 中间
                else if rel == 3 { sideways = 0 }  // 上家 → 最左
            }
            var cx = x
            for s in 0..<4 {
                if s == sideways {
                    TileArt.drawRotated(tile: tile, cx: cx + th / 2, cy: y + th - tw / 2,
                                        w: tw, h: th, degrees: 90, in: &ctx, u: u)
                    cx += th + gap
                } else {
                    drawTile(&ctx, tile, cx, y, tw, th)
                    cx += tw + gap
                }
            }
        case "kong_an":
            for k in 0..<3 { drawBack(&ctx, x + CGFloat(k) * (tw + gap), y, tw, th) }
            drawTile(&ctx, tile, x + 3 * (tw + gap), y, tw, th)
        default:
            for k in 0..<4 { drawTile(&ctx, tile, x + CGFloat(k) * (tw + gap), y, tw, th) }
        }
    }

    // MARK: - 中央毛毡 / 牌墙 / 牌河

    private func drawCenter(_ ctx: inout DrawContext, win: WindowInfo?) {
        let tx = CanvasText(context: ctx, u: u)
        let mt = metrics.matTop, mb = metrics.matBottom, cy = metrics.centerY
        fillRRect(&ctx, 80, mt, 240, mb - mt, 18, Palette.matFill)
        strokeRRect(&ctx, 80, mt, 240, mb - mt, 18, Palette.matStroke, 1.3)

        let plaqueR: CGFloat = 36
        let circle = Path(ellipseIn: drect(200 - plaqueR, cy - plaqueR, plaqueR * 2, plaqueR * 2))
        ctx.fill(circle, with: .radialGradient(
            Gradient(colors: [Color(hex: 0x4A3119), Color(hex: 0x1C1209)]),
            center: CGPoint(x: 200 * u, y: cy * u), startRadius: 0, endRadius: plaqueR * u))
        strokeCircle(&ctx, 200, cy, plaqueR, Palette.gold, 2)
        strokeCircle(&ctx, 200, cy, plaqueR - 5, Color(hex: 0xE8C477, alpha: 0.4), 1)
        tx.centered("牌墙", 200, cy - 15, size: 9.5, color: Palette.gold)
        tx.centered(String(state.wallLeft), 200, cy + 4, size: 20,
                    color: Palette.goldPale, weight: .bold, serif: true)
        tx.centered("张", 200, cy + 21, size: 8.5, color: Palette.muted)

        let river = state.river
        if river.count >= 4 {
            drawRiverZone(&ctx, tiles: river[2], x0: 134, y0: mt + 4, x1: 266, y1: cy - 42,
                          rowMajor: false)
            drawRiverZone(&ctx, tiles: river[0], x0: 134, y0: cy + 42, x1: 266, y1: mb - 6,
                          rowMajor: false)
            drawRiverZone(&ctx, tiles: river[3], x0: 84, y0: cy - 70, x1: 130, y1: cy + 80,
                          rowMajor: true)
            drawRiverZone(&ctx, tiles: river[1], x0: 270, y0: cy - 70, x1: 316, y1: cy + 80,
                          rowMajor: true)
        }
        drawLastDiscard(&ctx)
    }

    /// 在给定区域内画牌河：rowMajor=false 横向从左到右；true 先纵后横（侧家牌河）。
    private func drawRiverZone(_ ctx: inout DrawContext, tiles: [Int], x0: CGFloat, y0: CGFloat,
                               x1: CGFloat, y1: CGFloat, rowMajor: Bool) {
        guard !tiles.isEmpty else { return }
        let n = tiles.count
        let w = x1 - x0, h = y1 - y0
        if w <= 2 || h <= 2 { return }
        let gap: CGFloat = 1.15
        var tw: CGFloat = 22
        var th: CGFloat = 22 * 4 / 3
        var cols = 1, rows = 1
        var ok = false
        while tw >= 9.5 {
            th = tw * 4 / 3
            cols = max(1, Int(floor((w + gap) / (tw + gap))))
            rows = max(1, Int(floor((h + gap) / (th + gap))))
            if cols * rows >= n { ok = true; break }
            tw -= 0.5
        }
        _ = ok
        let cap = cols * rows
        let start = max(0, n - cap)
        let count = n - start
        let perRow = rowMajor ? rows : cols
        let lines = Int(ceil(CGFloat(count) / CGFloat(perRow)))
        let usedW = rowMajor ? CGFloat(lines) * (tw + gap) - gap
            : CGFloat(min(cols, count)) * (tw + gap) - gap
        let usedH = rowMajor ? CGFloat(min(rows, count)) * (th + gap) - gap
            : CGFloat(min(lines, rows)) * (th + gap) - gap
        let ox = x0 + max(0, (w - usedW) / 2)
        let oy = y0 + max(0, (h - usedH) / 2)
        for k in 0..<count {
            let idx = start + k
            let col = rowMajor ? k / rows : k % cols
            let row = rowMajor ? k % rows : k / cols
            let x = ox + CGFloat(col) * (tw + gap)
            let y = oy + CGFloat(row) * (th + gap)
            drawTile(&ctx, tiles[idx], x, y, tw, th)
        }
    }

    /// 毛毡左上角放大显示当前弃牌；最新弃牌被碰/杠/胡取走后 last_discard 为空，隐藏。
    private func drawLastDiscard(_ ctx: inout DrawContext) {
        guard let ld = state.lastDiscard, (0..<27).contains(ld.tile) else { return }
        let cy = metrics.centerY
        let y = metrics.matTop + 4
        let h = min(58, max(24, (cy - 74) - y - 5))
        let w = h * 0.75
        let x: CGFloat = 84
        fillRRect(&ctx, x - 5, y - 5, w + 10, h + 10, 9, Color(hex: 0x0A2C21, alpha: 0.72))
        strokeRRect(&ctx, x - 5, y - 5, w + 10, h + 10, 9, Color(hex: 0xE8C477, alpha: 0.60), 1.2)
        drawTile(&ctx, ld.tile, x, y, w, h, shadow: true)
    }

    // MARK: - 自己区域

    private func drawOwnArea(_ ctx: inout DrawContext) {
        let tx = CanvasText(context: ctx, u: u)
        let me = state.me
        let over = state.over
        let settled = state.settled
        let actions = state.actions
        let active = !over && !settled && !actions.isEmpty
        let dealer = state.dealer == 0
        let lastDis = isLastDiscarder(0)

        if lastDis { drawDiscardHalo(&ctx, 24, metrics.statusY, 13.5) }
        drawAvatar(&ctx, seat: 0, cx: 24, cy: metrics.statusY, r: 13.5, active: active, dealer: dealer)
        tx.left("你", 92, metrics.statusY - 8, size: 12,
                color: lastDis ? Palette.gold : Palette.text, weight: .semibold)
        let myScore = state.player(0)?.score ?? 0
        tx.left("累计 " + (myScore >= 0 ? "+" : "") + String(myScore), 92, metrics.statusY + 8,
                size: 9.5, color: Palette.gold)
        if let p0 = state.player(0) { drawSeatBadge(&ctx, 0, p0) }

        // 中央提示 / 轮次状态
        var msg: String
        if settled && reviewing {
            msg = "终局牌桌 · 可复盘"
        } else if settled {
            msg = "本局已结束"
        } else if let win = state.window {
            let fromName = state.player(win.from)?.nick ?? "?"
            let base = "\(fromName) 打出 \(TileNaming.name(win.tile))"
            msg = actions.contains("win") ? base + " · 可以胡（点炮）" : base + " · 可以碰/杠/胡"
        } else if state.canSelfWin {
            msg = "可以自摸！"
        } else if actions.contains("discard") {
            msg = "轮到你出牌"
        } else if actions.contains("miss") {
            msg = "请选择缺门"
        } else if state.aiOnly {
            msg = "你已胡牌 · 其他玩家出牌中…"
        } else {
            msg = "等待其他玩家…"
        }
        tx.centered(msg, 200, metrics.statusY, size: 11.5, color: Color(hex: 0xFFE9B8), weight: .semibold)

        if !settled {
            drawActionButtons(&ctx)
        }

        drawOwnMelds(&ctx)

        let handArr = state.hand
        let drawn = state.drawn
        let total = handArr.count + (drawn >= 0 ? 1 : 0)
        if state.isMissTurn || state.isExchangeTurn {
            if total > 0 { drawMissHand(&ctx) }
        } else {
            drawOwnHand(&ctx)
        }

        // 底部提示
        var hint: String?
        var hintColor = Palette.dim
        var hintWeight: Font.Weight = .regular
        var hintSize: CGFloat = 10
        if state.isExchangeTurn {
            hint = "点选手牌选3张同花色 · 再点确定"
            hintColor = Palette.goldHot; hintWeight = .semibold; hintSize = 10.5
        } else if state.isMissTurn {
            hint = "对照花色张数 · 选一门作缺门"
            hintColor = Palette.goldHot; hintWeight = .semibold; hintSize = 10.5
        } else if state.hasHumanWindow {
            hint = "请选择操作 · 或等待倒计时自动过"
            hintColor = Palette.goldHot; hintWeight = .semibold; hintSize = 10.5
        } else if let sel = selectedIndex, !settled, TableMetrics.handTileAt(state, index: sel) >= 0 {
            hint = "再点一次打出 \(TileNaming.name(TableMetrics.handTileAt(state, index: sel)))"
            hintColor = Palette.goldHot; hintWeight = .semibold; hintSize = 10.5
        } else if settled && reviewing {
            hint = "终局牌桌 · 点击下方返回结算"
        } else if settled {
            hint = nil
        } else if state.aiOnly {
            // 已胡后手牌不可操作：不要继续显示「点牌选择 · 再点一次打出」。
            hint = nil
        } else if managed {
            hint = "托管中 · 点击右上角可取消托管"
        } else {
            hint = "点牌选择 · 再点一次打出"
        }
        if let hint {
            tx.centered(hint, 200, dh - 24, size: hintSize, color: hintColor, weight: hintWeight)
        }
        _ = me
    }

    private func drawOwnHand(_ ctx: inout DrawContext) {
        let slots = TableMetrics.ownHandSlots(state)
        guard !slots.isEmpty else { return }
        var total = TableMetrics.ownTileW
        for i in 1..<slots.count {
            total += TableMetrics.ownGap + (slots[i].drawn ? TableMetrics.drawnGap : 0)
                + (slots[i].win ? TableMetrics.winGap : 0) + TableMetrics.ownTileW
        }
        var x = 200 - total / 2
        let y = metrics.handTop
        for (k, s) in slots.enumerated() {
            if k > 0 {
                x += TableMetrics.ownGap + (s.drawn ? TableMetrics.drawnGap : 0)
                    + (s.win ? TableMetrics.winGap : 0)
            }
            let sel = !state.settled && s.index >= 0 && s.index == selectedIndex
            let ty = y - (sel ? 8 : 0)
            if s.win {
                drawTile(&ctx, s.tile, x, ty, TableMetrics.ownTileW, TableMetrics.ownTileH,
                         shadow: true, winning: true)
            } else {
                drawTile(&ctx, s.tile, x, ty, TableMetrics.ownTileW, TableMetrics.ownTileH,
                         shadow: true, selected: sel, drawn: s.drawn)
            }
            x += TableMetrics.ownTileW
        }
    }

    private func drawOwnMelds(_ ctx: inout DrawContext) {
        let melds = state.player(0)?.melds ?? []
        let lines = TableMetrics.packMelds(melds, span: TableMetrics.ownSpan,
                                           tw: TableMetrics.ownTileW,
                                           th: TableMetrics.ownTileH, gap: TableMetrics.tileGap)
        guard !lines.isEmpty else { return }
        let anchorX: CGFloat = 200
        let anchorY = metrics.handTop + TableMetrics.ownTileH
        ctx.drawLayer { layer in
            layer.transform = CGAffineTransform(translationX: anchorX * u, y: anchorY * u)
            drawMeldsLocal(&layer, lines: lines, handDepth: TableMetrics.ownTileH, ownerSeat: 0,
                           tw: TableMetrics.ownTileW, th: TableMetrics.ownTileH,
                           gap: TableMetrics.tileGap)
        }
    }

    private func drawActionButtons(_ ctx: inout DrawContext) {
        let options: [String]
        if state.hasHumanWindow {
            options = state.responseOptions
        } else {
            options = state.selfOptions
        }
        guard !options.isEmpty else { return }
        let tx = CanvasText(context: ctx, u: u)
        for (kind, rect) in TableMetrics.actionRects(options, metrics: metrics) {
            let top: Color, bottom: Color, border: Color
            switch kind {
            case "win":
                top = Color(hex: 0xD75A4A); bottom = Color(hex: 0x9E2D24); border = Color(hex: 0xFFD98A)
            case "pung":
                top = Color(hex: 0x3EA36B); bottom = Color(hex: 0x1F6B47); border = Color(hex: 0xB9EBC9)
            case "kong_direct", "__kong__":
                top = Color(hex: 0x4B88C8); bottom = Color(hex: 0x2A5B93); border = Color(hex: 0xCBE6FF)
            default:
                top = Color(hex: 0x6C8173); bottom = Color(hex: 0x42574A); border = Color(hex: 0xC9D8CD)
            }
            let r = rect
            ctx.fill(Path(roundedRect: drect(r.minX, r.minY, r.width, r.height), cornerRadius: 10 * u),
                     with: .linearGradient(Gradient(colors: [top, bottom]),
                                           startPoint: CGPoint(x: r.minX * u, y: r.minY * u),
                                           endPoint: CGPoint(x: r.minX * u, y: r.maxY * u)))
            if kind == "win" {
                let phase = 0.5 + 0.5 * sin(Double(pulse) * 0.636)
                let glow = Color(hex: 0xFFD778, alpha: 0.18 + 0.22 * phase)
                strokeRRect(&ctx, r.minX - 2.2, r.minY - 2.2, r.width + 4.4, r.height + 4.4,
                            12, glow, 3.2)
            }
            strokeRRect(&ctx, r.minX, r.minY, r.width, r.height, 10, border, 1.6)
            fillRRect(&ctx, r.minX + 3, r.minY + 2, r.width - 6, 8, 6, Color.white.opacity(0.13))
            let name = label(for: kind)
            tx.centered(name, r.midX, r.midY, size: name.contains("·") ? 13.5 : 17,
                        color: Color.white, weight: .bold)
        }
    }

    private func drawWindowCountdown(_ ctx: inout DrawContext, _ win: WindowInfo) {
        let remaining = max(0, windowRemaining ?? Double(win.left))
        let frac = max(0, min(1, remaining / 8.0))
        let top = metrics.actionTop
        fillRRect(&ctx, 180, top - 8, 100, 4, 2, Color.black.opacity(0.33))
        fillRRect(&ctx, 180, top - 8, 100 * CGFloat(frac), 4, 2, Palette.gold)
        CanvasText(context: ctx, u: u).right("剩 \(Int(remaining.rounded()))s", 168, top - 6,
                                             size: 9.5, color: Palette.gold)
        if (0..<27).contains(win.tile) {
            drawTile(&ctx, win.tile, 14, top, 30, 40, shadow: true)
            strokeRRect(&ctx, 13, top - 1, 32, 42, 5, Palette.goldHot, 1.6)
        }
    }

    // MARK: - 定缺 / 换三张手牌

    private func drawMissHand(_ ctx: inout DrawContext) {
        let total = state.hand.count + (state.drawn >= 0 ? 1 : 0)
        guard total > 0 else { return }
        let gap: CGFloat = 2, rowGap: CGFloat = 3
        let tw = TableMetrics.missHandTileW(total)
        let th = tw * 4 / 3
        let rows = total <= 7 ? 1 : 2
        let perRow = (total + rows - 1) / rows
        let top = TableMetrics.missHandTopY(total, dh: dh)
        let exchange = state.isExchangeTurn
        for r in 0..<rows {
            let from = r * perRow
            let count = min(perRow, total - from)
            if count <= 0 { continue }
            let rowW = CGFloat(count) * tw + CGFloat(count - 1) * gap
            var x = (400 - rowW) / 2
            let y = top + CGFloat(r) * (th + rowGap)
            for k in 0..<count {
                let i = from + k
                let isDrawn = state.drawn >= 0 && i == total - 1
                let id = isDrawn ? state.drawn : state.hand[i]
                let sel = exchange && exchangePicks.contains(i)
                let ty = y - (sel ? 6 : 0)
                drawTile(&ctx, id, x, ty, tw, th, shadow: true, selected: sel,
                         drawn: isDrawn && !sel)
                x += tw + gap
            }
        }
    }

    // MARK: - 浮层：换三张 / 定缺 / 多杠选择

    private func drawExchangeOverlay(_ ctx: inout DrawContext) {
        let tx = CanvasText(context: ctx, u: u)
        let cut = TableMetrics.handCutY(state, metrics: metrics)
        ctx.fill(Path(drect(0, 0, 400, max(0, cut))), with: .color(Color.black.opacity(0.69)))
        let top = TableMetrics.exchangeOverlayTop(dh: dh)
        let bottom = top + 206
        fillRRect(&ctx, 34, top, 332, 206, 18, Palette.panel.opacity(0.95))
        strokeRRect(&ctx, 34, top, 332, 206, 18, Palette.gold, 1.8)
        tx.centered("换三张", 200, top + 32, size: 21, color: Palette.gold, serif: true)
        tx.centered("选3张同花色的牌，四家按逆时针同时交换", 200, top + 58, size: 10.5, color: Palette.muted)

        let tiles = exchangePicks.compactMap { TableMetrics.handTileAt(state, index: $0) }
        let sameSuit = tiles.allSatisfy { $0 / 9 == (tiles.first ?? 0) / 9 }
        let status: String
        if tiles.isEmpty {
            status = "已选 0/3 · 需同一花色"
        } else if !sameSuit {
            status = "花色不一致"
        } else {
            status = "已选 \(tiles.count)/3 · \(Suit.cn[tiles[0] / 9])"
        }
        tx.centered(status, 200, top + 90, size: 13,
                    color: tiles.count == 3 && sameSuit ? Palette.gold : Palette.text, weight: .semibold)

        let ready = tiles.count == 3 && sameSuit
        let bx: CGFloat = 128, bw: CGFloat = 144, by = top + 112, bh: CGFloat = 42
        let topColor = ready ? Color(hex: 0x3EA36B) : Color(hex: 0x4A6155)
        let bottomColor = ready ? Color(hex: 0x1F6B47) : Color(hex: 0x30453A)
        ctx.fill(Path(roundedRect: drect(bx, by, bw, bh), cornerRadius: 12 * u),
                 with: .linearGradient(Gradient(colors: [topColor, bottomColor]),
                                       startPoint: CGPoint(x: bx * u, y: by * u),
                                       endPoint: CGPoint(x: bx * u, y: (by + bh) * u)))
        strokeRRect(&ctx, bx, by, bw, bh, 12, ready ? Palette.gold : Color(hex: 0x6C8173), 1.6)
        tx.centered(ready ? "确认换三张" : "选满3张同花色牌", 200, by + bh / 2, size: 15,
                    color: ready ? Color(hex: 0xEFFFF2) : Color(hex: 0xB7C9BD), weight: .semibold)
        tx.centered("你的3张交给下家 · 收到上家的3张", 200, bottom - 18, size: 9, color: Palette.muted)
    }

    private func drawMissOverlay(_ ctx: inout DrawContext) {
        let tx = CanvasText(context: ctx, u: u)
        let cut = TableMetrics.handCutY(state, metrics: metrics)
        ctx.fill(Path(drect(0, 0, 400, max(0, cut))), with: .color(Color.black.opacity(0.69)))
        let top = TableMetrics.missOverlayTop(dh: dh)
        let bottom = top + 250
        fillRRect(&ctx, 34, top, 332, 250, 18, Palette.panel.opacity(0.95))
        strokeRRect(&ctx, 34, top, 332, 250, 18, Palette.gold, 1.8)
        tx.centered("定缺", 200, top + 34, size: 21, color: Palette.gold, serif: true)
        tx.centered("选择一门作缺门：缺门牌不能碰、杠", 200, top + 58, size: 10.5, color: Palette.muted)
        let counts = state.me.suitCounts
        for (s, rect) in TableMetrics.missRects(dh: dh) {
            let r = rect
            fillRRect(&ctx, r.minX, r.minY, r.width, r.height, 12, Color(hex: 0x164C37))
            strokeRRect(&ctx, r.minX, r.minY, r.width, r.height, 12, Suit.colors[s], 1.8)
            tx.centered(Suit.cn[s], r.midX, r.minY + 34, size: 26, color: Suit.colors[s],
                        weight: .bold, serif: true)
            let cnt = s < counts.count ? counts[s] : 0
            tx.centered("\(cnt) 张", r.midX, r.minY + 68, size: 11, color: Palette.text)
        }
        tx.centered("提示：一般选张数最少的那门", 200, bottom - 18, size: 9.5, color: Palette.dim)
    }

    private func drawKongChooser(_ ctx: inout DrawContext) {
        let tx = CanvasText(context: ctx, u: u)
        let kongs = state.kongs
        guard !kongs.isEmpty else { return }
        ctx.fill(Path(drect(0, 0, 400, dh)), with: .color(Color.black.opacity(0.69)))
        let panel = TableMetrics.kongPanelRect(count: kongs.count, dh: dh)
        let top = panel.top, bottom = panel.bottom
        fillRRect(&ctx, 40, top, 320, bottom - top, 18, Palette.panel.opacity(0.95))
        strokeRRect(&ctx, 40, top, 320, bottom - top, 18, Palette.gold, 1.8)
        tx.centered("选择要杠的牌", 200, top + 32, size: 20, color: Palette.gold, serif: true)
        let rects = TableMetrics.kongRects(kongs: kongs, dh: dh)
        for (k, r) in rects {
            drawTile(&ctx, k.tile, r.minX, r.minY, r.width, r.height, shadow: true)
            tx.centered(k.label, r.midX, r.maxY + 12, size: 9, color: Palette.muted)
        }
    }
}
