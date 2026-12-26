//
//  DrawSurface.swift — 兼容 iOS 14 的绘制层。
//
//  iOS 端用 Core Graphics + UIViewRepresentable（不依赖 SwiftUI.Canvas，后者需要 iOS 15）；
//  macOS 主机预览用 SwiftUI.Canvas（GraphicsContext），保证 ImageRenderer 截图仍然可用。
//  TableRenderer / TileArt 只依赖本文件定义的 DrawContext 统一接口。
//
import SwiftUI
import CoreGraphics

#if os(iOS)
import UIKit
#elseif os(macOS)
import AppKit
#endif

/// 填充/描边着色。对应 SwiftUI 的 GraphicsContext.Shading 子集（color / 线性 / 径向）。
enum DrawShading {
    case color(Color)
    case linearGradient(Gradient, startPoint: CGPoint, endPoint: CGPoint)
    case radialGradient(Gradient, center: CGPoint, startRadius: CGFloat, endRadius: CGFloat)
}

/// 与 Canvas 的 UnitPoint 等价的文字锚点（只用于垂直居中的单行文字）。
enum DrawTextAnchor {
    case center
    case leading
    case trailing
}

#if os(iOS)

struct DrawContext {
    let cg: CGContext
    var base: CGAffineTransform = .identity
    var transform: CGAffineTransform = .identity
    var clipPath: Path?

    init(cg: CGContext, base: CGAffineTransform = .identity,
         transform: CGAffineTransform = .identity, clipPath: Path? = nil) {
        self.cg = cg
        self.base = base
        self.transform = transform
        self.clipPath = clipPath
    }

    var effectiveTransform: CGAffineTransform { base.concatenating(transform) }

    private func cgGradient(_ gradient: Gradient) -> CGGradient? {
        let stops = gradient.stops
        guard !stops.isEmpty else { return nil }
        let colors = stops.map { UIColor($0.color).cgColor } as CFArray
        let locations = stops.map { CGFloat($0.location) }
        return CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
                          colors: colors, locations: locations)
    }

    func fill(_ path: Path, with shading: DrawShading) {
        cg.saveGState()
        cg.concatenate(effectiveTransform)
        if let clipPath {
            cg.addPath(clipPath.cgPath)
            cg.clip()
        }
        switch shading {
        case .color(let color):
            cg.addPath(path.cgPath)
            cg.setFillColor(UIColor(color).cgColor)
            cg.fillPath()
        case .linearGradient(let gradient, let startPoint, let endPoint):
            cg.addPath(path.cgPath)
            cg.clip()
            if let g = cgGradient(gradient) {
                cg.drawLinearGradient(g, start: startPoint, end: endPoint, options: [])
            }
        case .radialGradient(let gradient, let center, let startRadius, let endRadius):
            cg.addPath(path.cgPath)
            cg.clip()
            if let g = cgGradient(gradient) {
                cg.drawRadialGradient(g, startCenter: center, startRadius: startRadius,
                                      endCenter: center, endRadius: endRadius, options: [])
            }
        }
        cg.restoreGState()
    }

    func stroke(_ path: Path, with shading: DrawShading, lineWidth: CGFloat) {
        cg.saveGState()
        cg.concatenate(effectiveTransform)
        if let clipPath {
            cg.addPath(clipPath.cgPath)
            cg.clip()
        }
        cg.setLineWidth(lineWidth)
        cg.setLineCap(.round)
        cg.setLineJoin(.round)
        switch shading {
        case .color(let color):
            cg.addPath(path.cgPath)
            cg.setStrokeColor(UIColor(color).cgColor)
            cg.strokePath()
        case .linearGradient(let gradient, let startPoint, let endPoint):
            cg.addPath(path.cgPath)
            cg.replacePathWithStrokedPath()
            cg.clip()
            if let g = cgGradient(gradient) {
                cg.drawLinearGradient(g, start: startPoint, end: endPoint, options: [])
            }
        case .radialGradient(let gradient, let center, let startRadius, let endRadius):
            cg.addPath(path.cgPath)
            cg.replacePathWithStrokedPath()
            cg.clip()
            if let g = cgGradient(gradient) {
                cg.drawRadialGradient(g, startCenter: center, startRadius: startRadius,
                                      endCenter: center, endRadius: endRadius, options: [])
            }
        }
        cg.restoreGState()
    }

    func draw(_ image: CGImage, in rect: CGRect) {
        cg.saveGState()
        cg.concatenate(effectiveTransform)
        if let clipPath {
            cg.addPath(clipPath.cgPath)
            cg.clip()
        }
        UIImage(cgImage: image, scale: 1, orientation: .up).draw(in: rect)
        cg.restoreGState()
    }

    func drawLayer(_ body: (inout DrawContext) -> Void) {
        var child = DrawContext(cg: cg, base: effectiveTransform,
                                transform: .identity, clipPath: clipPath)
        body(&child)
    }

    mutating func clip(to path: Path) {
        clipPath = path
    }

    func drawText(_ text: String, at point: CGPoint, anchor: DrawTextAnchor,
                  size: CGFloat, color: Color, weight: Font.Weight,
                  serif: Bool, mono: Bool) {
        let font: UIFont
        if serif {
            font = UIFont(name: "Songti SC", size: size) ?? UIFont.boldSystemFont(ofSize: size)
        } else if mono {
            font = UIFont.monospacedSystemFont(ofSize: size, weight: Self.uiWeight(weight))
        } else {
            font = UIFont.systemFont(ofSize: size, weight: Self.uiWeight(weight))
        }
        let attr = NSAttributedString(string: text,
                                      attributes: [.font: font, .foregroundColor: UIColor(color)])
        let sz = attr.size()
        var x = point.x
        switch anchor {
        case .center: x -= sz.width / 2
        case .trailing: x -= sz.width
        case .leading: break
        }
        let rect = CGRect(x: x, y: point.y - sz.height / 2, width: sz.width, height: sz.height)
        cg.saveGState()
        cg.concatenate(effectiveTransform)
        if let clipPath {
            cg.addPath(clipPath.cgPath)
            cg.clip()
        }
        attr.draw(in: rect)
        cg.restoreGState()
    }

    private static func uiWeight(_ w: Font.Weight) -> UIFont.Weight {
        switch w {
        case .ultraLight: return .ultraLight
        case .thin: return .thin
        case .light: return .light
        case .regular: return .regular
        case .medium: return .medium
        case .semibold: return .semibold
        case .bold: return .bold
        case .heavy: return .heavy
        case .black: return .black
        default: return .regular
        }
    }
}

/// iOS 14 兼容的 Canvas 替身：Core Graphics 直接绘制到 UIView。
struct CanvasView: UIViewRepresentable {
    let drawBlock: (inout DrawContext, CGSize) -> Void

    func makeUIView(context: Context) -> CanvasHostView {
        let view = CanvasHostView()
        view.drawBlock = drawBlock
        return view
    }

    func updateUIView(_ uiView: CanvasHostView, context: Context) {
        uiView.drawBlock = drawBlock
        uiView.setNeedsDisplay()
    }
}

final class CanvasHostView: UIView {
    var drawBlock: ((inout DrawContext, CGSize) -> Void)?

    override init(frame: CGRect) {
        super.init(frame: frame)
        isOpaque = false
        backgroundColor = .clear
        contentMode = .redraw
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func draw(_ rect: CGRect) {
        guard let cg = UIGraphicsGetCurrentContext(), let block = drawBlock else { return }
        var ctx = DrawContext(cg: cg)
        block(&ctx, bounds.size)
    }
}

#elseif os(macOS)

struct DrawContext {
    var gc: GraphicsContext
    var transform: CGAffineTransform = .identity
    var clipPath: Path?

    init(gc: GraphicsContext, transform: CGAffineTransform = .identity, clipPath: Path? = nil) {
        self.gc = gc
        self.transform = transform
        self.clipPath = clipPath
    }

    private func adjusted(_ c: inout GraphicsContext) {
        c.transform = c.transform.concatenating(transform)
        if let clipPath { c.clip(to: clipPath) }
    }

    func fill(_ path: Path, with shading: DrawShading) {
        var c = gc
        adjusted(&c)
        switch shading {
        case .color(let color):
            c.fill(path, with: .color(color))
        case .linearGradient(let gradient, let startPoint, let endPoint):
            c.fill(path, with: .linearGradient(gradient, startPoint: startPoint, endPoint: endPoint))
        case .radialGradient(let gradient, let center, let startRadius, let endRadius):
            c.fill(path, with: .radialGradient(gradient, center: center,
                                               startRadius: startRadius, endRadius: endRadius))
        }
    }

    func stroke(_ path: Path, with shading: DrawShading, lineWidth: CGFloat) {
        var c = gc
        adjusted(&c)
        switch shading {
        case .color(let color):
            c.stroke(path, with: .color(color), lineWidth: lineWidth)
        case .linearGradient(let gradient, let startPoint, let endPoint):
            c.stroke(path, with: .linearGradient(gradient, startPoint: startPoint, endPoint: endPoint),
                     lineWidth: lineWidth)
        case .radialGradient(let gradient, let center, let startRadius, let endRadius):
            c.stroke(path, with: .radialGradient(gradient, center: center,
                                                 startRadius: startRadius, endRadius: endRadius),
                     lineWidth: lineWidth)
        }
    }

    func draw(_ image: CGImage, in rect: CGRect) {
        var c = gc
        adjusted(&c)
        c.draw(Image(decorative: image, scale: 1, orientation: .up), in: rect)
    }

    func drawLayer(_ body: (inout DrawContext) -> Void) {
        var c = gc
        c.transform = c.transform.concatenating(transform)
        c.drawLayer { layer in
            var child = DrawContext(gc: layer, clipPath: clipPath)
            body(&child)
        }
    }

    mutating func clip(to path: Path) {
        clipPath = path
    }

    func drawText(_ text: String, at point: CGPoint, anchor: DrawTextAnchor,
                  size: CGFloat, color: Color, weight: Font.Weight,
                  serif: Bool, mono: Bool) {
        var c = gc
        adjusted(&c)
        let font: Font = serif ? Typography.serif(size)
            : (mono ? Typography.mono(size) : Typography.sans(size, weight))
        let resolved = c.resolve(Text(text).font(font).foregroundColor(color))
        let a: UnitPoint = anchor == .center ? .center
            : (anchor == .leading ? .leading : .trailing)
        c.draw(resolved, at: point, anchor: a)
    }
}

/// macOS 主机预览继续用 SwiftUI Canvas（ImageRenderer 可截图）。
struct CanvasView: View {
    let drawBlock: (inout DrawContext, CGSize) -> Void

    var body: some View {
        Canvas { context, size in
            var ctx = DrawContext(gc: context)
            drawBlock(&ctx, size)
        }
    }
}

#endif
