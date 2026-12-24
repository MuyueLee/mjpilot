//
//  TileArt.swift — 牌面素材加载与 Canvas 牌张绘制。
//
//  素材来自 assets/tiles-v1/individual（27 张数牌 + 牌背，180×240 RGBA）。
//  只做绘制与状态叠加（选中金框、新摸牌描边、胡牌金框角标），不含任何规则。
//
import Foundation
import CoreGraphics
import ImageIO
import SwiftUI

final class TileStore {
    static let shared = TileStore()
    private let lock = NSLock()
    private var directory: URL?
    private var cache: [String: CGImage] = [:]
    private let suitNames = ["tiao", "tong", "wan"]

    init() {
        if let dir = AppEnvironment.tilesDirectory() { directory = dir }
    }

    func configure(directory: URL) {
        lock.lock()
        defer { lock.unlock() }
        if self.directory?.path != directory.path {
            self.directory = directory
            cache.removeAll()
        }
    }

    private func fileName(tile: Int) -> String {
        let suit = suitNames[max(0, min(2, tile / 9))]
        let rank = tile % 9 + 1
        return String(format: "tile_%02d_%@.png", rank, suit)
    }

    private func image(named name: String) -> CGImage? {
        lock.lock()
        defer { lock.unlock() }
        if let cached = cache[name] { return cached }
        guard let dir = directory else { return nil }
        let url = dir.appendingPathComponent(name)
        guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
              let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { return nil }
        cache[name] = img
        return img
    }

    func tile(_ id: Int) -> CGImage? {
        guard (0..<27).contains(id) else { return nil }
        return image(named: fileName(tile: id))
    }

    var back: CGImage? { image(named: "tile_back.png") }
}

struct TileStyle {
    var shadow = false
    var selected = false
    var drawn = false
    var winning = false
    var dimmed = false
}

enum TileArt {
    static let aspect: CGFloat = 4.0 / 3.0

    static func draw(tile id: Int, rect: CGRect, in ctx: inout GraphicsContext,
                     u: CGFloat, style: TileStyle = TileStyle()) {
        if style.shadow {
            let shadowRect = rect.offsetBy(dx: 1.2 * u, dy: 2.2 * u)
            ctx.fill(Path(roundedRect: shadowRect, cornerRadius: 5 * u),
                     with: .color(Color.black.opacity(0.27)))
        }
        if let img = TileStore.shared.tile(id) {
            ctx.draw(Image(decorative: img, scale: 1, orientation: .up), in: rect)
        } else {
            let r = Path(roundedRect: rect, cornerRadius: 5 * u)
            ctx.fill(r, with: .color(Color(hex: 0xF7F0DF)))
            ctx.stroke(r, with: .color(Color(hex: 0xC9BFA4)), lineWidth: 1 * u)
            let text = CanvasText(context: ctx, u: u)
            let design = CGRect(x: rect.minX / u, y: rect.minY / u,
                                width: rect.width / u, height: rect.height / u)
            text.centered(TileNaming.name(id), design.midX, design.midY,
                          size: min(11, design.height * 0.42), color: Color(hex: 0x222222), weight: .bold)
        }
        let corner = 5 * u
        if style.dimmed {
            ctx.fill(Path(roundedRect: rect, cornerRadius: corner),
                     with: .color(Color.black.opacity(0.35)))
        }
        if style.selected {
            let r = rect.insetBy(dx: -1.2 * u, dy: -1.2 * u)
            ctx.stroke(Path(roundedRect: r, cornerRadius: corner), with: .color(Palette.goldHot),
                       lineWidth: 2 * u)
        }
        if style.drawn && !style.winning {
            let r = rect.insetBy(dx: -0.8 * u, dy: -0.8 * u)
            ctx.stroke(Path(roundedRect: r, cornerRadius: corner),
                       with: .color(Color(hex: 0xFFE08A, alpha: 0.67)), lineWidth: 1.3 * u)
        }
        if style.winning {
            markWinningTile(rect: rect, in: &ctx, u: u)
        }
    }

    static func drawBack(rect: CGRect, in ctx: inout GraphicsContext, u: CGFloat, shadow: Bool = false) {
        if shadow {
            let shadowRect = rect.offsetBy(dx: 1.2 * u, dy: 2.2 * u)
            ctx.fill(Path(roundedRect: shadowRect, cornerRadius: 5 * u),
                     with: .color(Color.black.opacity(0.27)))
        }
        if let img = TileStore.shared.back {
            ctx.draw(Image(decorative: img, scale: 1, orientation: .up), in: rect)
        } else {
            let r = Path(roundedRect: rect, cornerRadius: 5 * u)
            ctx.fill(r, with: .color(Color(hex: 0x145A40)))
            ctx.stroke(r, with: .color(Palette.goldDark.opacity(0.7)), lineWidth: 1 * u)
        }
    }

    /// 胡牌张：金框 + 小号“胡”角标（任意旋转的局部坐标中也可用）。
    static func markWinningTile(rect: CGRect, in ctx: inout GraphicsContext, u: CGFloat) {
        let r = rect.insetBy(dx: -1.2 * u, dy: -1.2 * u)
        ctx.stroke(Path(roundedRect: r, cornerRadius: 4.5 * u),
                   with: .color(Color(hex: 0xFFDD8C)), lineWidth: 2.1 * u)
        let w = rect.width / u
        let ms = max(4.8, min(9, w * 0.30))
        let bw = ms * 1.7, bh = ms * 1.35
        let bx = rect.maxX / u - bw - 1.6
        let by = rect.minY / u + 1.6
        let badge = CGRect(x: bx * u, y: by * u, width: bw * u, height: bh * u)
        ctx.fill(Path(roundedRect: badge, cornerRadius: 3 * u),
                 with: .color(Color(hex: 0xB07A25, alpha: 0.9)))
        CanvasText(context: ctx, u: u).centered("胡", bx + bw / 2, by + bh / 2, size: ms,
                                              color: Color(hex: 0xFFF6D8), weight: .bold)
    }

    /// 以 (cx, cy) 为旋转中心画一张牌（用于打杠横放与首页牌扇）。
    static func drawRotated(tile id: Int, cx: CGFloat, cy: CGFloat, w: CGFloat, h: CGFloat,
                            degrees: CGFloat, in ctx: inout GraphicsContext, u: CGFloat,
                            style: TileStyle = TileStyle()) {
        ctx.drawLayer { layer in
            layer.transform = CGAffineTransform(translationX: cx * u, y: cy * u)
                .rotated(by: degrees * .pi / 180)
            let rect = CGRect(x: -w * u / 2, y: -h * u / 2, width: w * u, height: h * u)
            var layer2 = layer
            draw(tile: id, rect: rect, in: &layer2, u: u, style: style)
        }
    }
}
