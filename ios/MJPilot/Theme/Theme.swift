//
//  Theme.swift — mjpilot iOS 的视觉 token。
//
//  颜色、字号与比例来自 Android GameView 的实测常量（400 设计单位宽，1u = 屏宽 / 400），
//  在 iOS 上按安全区宽度等比缩放。详细对照见 design/21-ios-ux-spec.md。
//
import SwiftUI

extension Color {
    /// 0xRRGGBB + alpha。
    init(hex: UInt32, alpha: Double = 1.0) {
        let r = Double((hex >> 16) & 0xFF) / 255.0
        let g = Double((hex >> 8) & 0xFF) / 255.0
        let b = Double(hex & 0xFF) / 255.0
        self.init(.sRGB, red: r, green: g, blue: b, opacity: alpha)
    }
}

enum Palette {
    // 牌桌
    static let bgTop = Color(hex: 0x15553C)
    static let bgMid = Color(hex: 0x0C3F2E)
    static let bgBottom = Color(hex: 0x06261B)
    static let glow = Color(hex: 0x1F8A60)
    static let header = Color(hex: 0x061F17, alpha: 0.87)
    // 金色系
    static let gold = Color(hex: 0xE8C477)
    static let goldDark = Color(hex: 0xAA7A28)
    static let goldLight = Color(hex: 0xFFF0BE)
    static let goldPale = Color(hex: 0xFFFFE9B8)
    static let goldHot = Color(hex: 0xFFFFD76A)
    // 文字
    static let text = Color(hex: 0xFFF4D8)
    static let muted = Color(hex: 0xB7D1BE)
    static let dim = Color(hex: 0xD7E8DA, alpha: 0.6)
    // 牌桌组件
    static let panel = Color(hex: 0x0D3728)
    static let panelDeep = Color(hex: 0x0A2C21)
    static let matFill = Color(hex: 0x0A2C21, alpha: 0.60)
    static let matStroke = Color(hex: 0xE8C477, alpha: 0.33)
    static let seatBadgeBlue = Color(hex: 0x1D4265, alpha: 0.8)
    static let seatBadgeBlueText = Color(hex: 0xCBE6FF)
    static let seatBadgeWin = Color(hex: 0x1F6B46, alpha: 0.8)
    static let seatBadgeWinText = Color(hex: 0xFFE8A3)
    static let suitGreen = Color(hex: 0x3FA36B)
    static let suitBlue = Color(hex: 0x4E8FD0)
    static let suitRed = Color(hex: 0xD0574B)
    static let positive = Color(hex: 0xFFFFE08A)
    static let negative = Color(hex: 0xFFFF9C8E)
    static let danger = Color(hex: 0xC5433A)
    static let success = Color(hex: 0x2F9D66)
    static let blueAccent = Color(hex: 0x3E76B8)
    static let tileBacking = Color(hex: 0x0E4733)
    static let tileBackingSettle = Color(hex: 0x0C3626)
    static let tileOutlineDark = Color(hex: 0x3A2716)
    static let cardFill = Color(hex: 0x000000, alpha: 0.20)
}

enum Suit {
    static let cn = ["条", "筒", "万"]
    static let colors: [Color] = [Palette.suitGreen, Palette.suitBlue, Palette.suitRed]
}

enum Seat {
    static let cn = ["东", "南", "西", "北"]
}

enum AppInfo {
    static let displayName = "川麻血战"
    static let version = "0.7.0-ios.2"
    static let marketingVersion = "0.7.0"
    static let buildNumber = "2"
    static let coreVersion = "0.7.0"
    static let contractVersion = "mobile-view/v1"
}

/// 设计坐标中的文字字体。u 为安全区宽度 / 400。
enum Typography {
    static func sans(_ size: CGFloat, _ weight: Font.Weight = .regular) -> Font {
        .system(size: size, weight: weight)
    }
    static func serif(_ size: CGFloat) -> Font {
        .custom("Songti SC", size: size).weight(.bold)
    }
    static func mono(_ size: CGFloat) -> Font {
        .system(size: size, weight: .medium, design: .monospaced)
    }
}

extension CGPoint {
    static func + (lhs: CGPoint, rhs: CGPoint) -> CGPoint {
        CGPoint(x: lhs.x + rhs.x, y: lhs.y + rhs.y)
    }
}

extension CGRect {
    /// 设计坐标矩形 → 视图坐标。
    func scaled(_ u: CGFloat) -> CGRect {
        CGRect(x: minX * u, y: minY * u, width: width * u, height: height * u)
    }
    var center: CGPoint { CGPoint(x: midX, y: midY) }
    func containsDesign(_ p: CGPoint, slack: CGFloat = 0) -> Bool {
        insetBy(dx: -slack, dy: -slack).contains(p)
    }
}

/// 通用文本绘制：在 Canvas 中以设计坐标（u 缩放）写一行居中/左/右对齐文字。
struct CanvasText {
    let context: GraphicsContext
    let u: CGFloat

    func centered(_ text: String, _ x: CGFloat, _ y: CGFloat, size: CGFloat,
                  color: Color = Palette.text, weight: Font.Weight = .regular,
                  serif: Bool = false, mono: Bool = false) {
        let font: Font = serif ? Typography.serif(size * u)
            : (mono ? Typography.mono(size * u) : Typography.sans(size * u, weight))
        let resolved = context.resolve(Text(text).font(font).foregroundColor(color))
        context.draw(resolved, at: CGPoint(x: x * u, y: y * u), anchor: .center)
    }

    func left(_ text: String, _ x: CGFloat, _ y: CGFloat, size: CGFloat,
              color: Color = Palette.text, weight: Font.Weight = .regular,
              serif: Bool = false, mono: Bool = false) {
        let font: Font = serif ? Typography.serif(size * u)
            : (mono ? Typography.mono(size * u) : Typography.sans(size * u, weight))
        let resolved = context.resolve(Text(text).font(font).foregroundColor(color))
        context.draw(resolved, at: CGPoint(x: x * u, y: y * u), anchor: .leading)
    }

    func right(_ text: String, _ x: CGFloat, _ y: CGFloat, size: CGFloat,
               color: Color = Palette.text, weight: Font.Weight = .regular,
               serif: Bool = false, mono: Bool = false) {
        let font: Font = serif ? Typography.serif(size * u)
            : (mono ? Typography.mono(size * u) : Typography.sans(size * u, weight))
        let resolved = context.resolve(Text(text).font(font).foregroundColor(color))
        context.draw(resolved, at: CGPoint(x: x * u, y: y * u), anchor: .trailing)
    }
}
