//
//  BackdropView.swift — 全屏绿呢背景（渐变 + 中心柔光 + 菱形暗纹 + 四角金线）。
//  只负责背景，Home / Game / 规则浮层共用。
//
import SwiftUI

struct BackdropView: View {
    var body: some View {
        GeometryReader { geo in
            let w = max(1, geo.size.width)
            let h = max(1, geo.size.height)
            let u = w / 400
            let dh = h / u
            CanvasView { ctx, _ in
                let full = CGRect(x: 0, y: 0, width: w, height: h)
                ctx.fill(Path(full), with: .linearGradient(
                    Gradient(colors: [Palette.bgTop, Palette.bgMid, Palette.bgBottom]),
                    startPoint: .zero, endPoint: CGPoint(x: 0, y: h)))
                ctx.fill(Path(full), with: .radialGradient(
                    Gradient(colors: [Palette.glow.opacity(0.20), Palette.glow.opacity(0.0)]),
                    center: CGPoint(x: w * 0.5, y: h * 0.42),
                    startRadius: 0, endRadius: max(w, h) * 0.62))
                var pattern = Path()
                var i = -8
                while i < 26 {
                    let x = CGFloat(i) * 44 * u
                    pattern.move(to: CGPoint(x: x, y: 0))
                    pattern.addLine(to: CGPoint(x: x + dh * 0.7 * u, y: h))
                    pattern.move(to: CGPoint(x: x, y: 0))
                    pattern.addLine(to: CGPoint(x: x - dh * 0.7 * u, y: h))
                    i += 1
                }
                ctx.stroke(pattern, with: .color(Color(hex: 0xE8C477, alpha: 0.07)), lineWidth: 0.6 * u)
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
        }
        .ignoresSafeArea()
    }
}
