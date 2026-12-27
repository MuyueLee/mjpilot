//
//  HomeView.swift — 首页：牌扇、标题、单机开局、难度/换三张/玩法说明与自检状态。
//
import SwiftUI

struct BundleTileImage: View {
    let tile: Int
    var body: some View {
        if let cg = TileStore.shared.tile(tile) {
            Image(decorative: cg, scale: 1, orientation: .up)
                .resizable()
                .interpolation(.high)
                .aspectRatio(3.0 / 4.0, contentMode: .fit)
        } else {
            RoundedRectangle(cornerRadius: 4)
                .fill(Color(hex: 0xF7F0DF))
                .overlay(Text(TileNaming.name(tile)).font(.system(size: 12, weight: .bold))
                    .foregroundColor(Color(hex: 0x222222)))
        }
    }
}

private struct OpponentEditor: View {
    private struct Entry: Codable {
        var name = ""
        var avatar = ""
    }

    private static let file = AppEnvironment.supportDirectory().appendingPathComponent("opponents.json")
    private let seats = ["右手（南）", "对家（西）", "左手（北）"]
    private let icons = ["", "🐼", "🐯", "🐱", "🐶", "🐵", "🐰", "🐸", "🐧"]
    @Environment(\.presentationMode) private var presentationMode
    @State private var rows: [Entry] = {
        if let data = try? Data(contentsOf: OpponentEditor.file),
           let items = try? JSONDecoder().decode([Entry].self, from: data), items.count == 3 {
            return items
        }
        return Array(repeating: Entry(), count: 3)
    }()
    @State private var errorText = ""

    var body: some View {
        VStack {
            HStack {
                Button("取消") { presentationMode.wrappedValue.dismiss() }
                Spacer()
                Text("单机对手").font(.headline)
                Spacer()
                Button("保存") { save() }
            }.padding()
            Form {
                ForEach(0..<3, id: \.self) { index in
                    Section(header: Text(seats[index])) {
                        TextField("名字留空随机，最多4字", text: $rows[index].name)
                        Picker("头像", selection: $rows[index].avatar) {
                            ForEach(icons, id: \.self) { icon in
                                Text(icon.isEmpty ? "默认" : icon).tag(icon)
                            }
                        }.pickerStyle(MenuPickerStyle())
                    }
                }
                Button("恢复默认") {
                    rows = Array(repeating: Entry(), count: 3)
                    errorText = ""
                }
            }
            Text(errorText.isEmpty ? "保存后从新开的一桌生效" : errorText)
                .foregroundColor(errorText.isEmpty ? .secondary : .red)
                .padding(.bottom)
        }.frame(minWidth: 300, minHeight: 340)
    }

    private func save() {
        for index in rows.indices {
            let name = rows[index].name.trimmingCharacters(in: .whitespacesAndNewlines)
            guard name.unicodeScalars.count <= 4 else {
                errorText = "\(seats[index])名字最多4字"
                return
            }
            rows[index].name = name
        }
        do {
            _ = AppEnvironment.ensureDirectory(Self.file.deletingLastPathComponent())
            try JSONEncoder().encode(rows).write(to: Self.file, options: .atomic)
            presentationMode.wrappedValue.dismiss()
        } catch {
            errorText = "无法保存，请检查存储空间"
        }
    }
}

struct HomeView: View {
    @EnvironmentObject var model: AppModel
    @State private var showRules = false
    @State private var showOpponents = false

    var body: some View {
        GeometryReader { geo in
            let w = max(1, geo.size.width)
            let u = w / 400
            let dh = geo.size.height / u
            let fanIds = [18, 19, 20, 21, 22]
            ZStack(alignment: .topLeading) {
                // 牌扇装饰（一万…五万）
                ForEach(Array(fanIds.enumerated()), id: \.offset) { index, id in
                    let offset = index - 2
                    let cx: CGFloat = 200 + CGFloat(offset) * 44
                    let cy: CGFloat = dh * 0.205 - CGFloat(abs(offset)) * 5
                    BundleTileImage(tile: id)
                        .frame(width: 54 * u, height: 72 * u)
                        .rotationEffect(.degrees(Double(offset) * 8))
                        .shadow(color: Color.black.opacity(0.35), radius: 3.5 * u, x: 1.2 * u, y: 3 * u)
                        .position(x: cx * u, y: cy * u)
                        .zIndex(Double(2 - abs(offset)))
                }

                // 标题
                Text("川麻血战")
                    .font(Typography.serif(47 * u))
                    .foregroundColor(Palette.gold)
                    .shadow(color: Color.black.opacity(0.55), radius: 0, x: 0, y: 2.5 * u)
                    .position(x: 200 * u, y: dh * 0.355 * u)
                    // 供 XCUITest / VoiceOver 读取当前安全区布局（只含尺寸，不含任何对局数据）。
                    .accessibilityIdentifier("home.metrics")
                    .accessibilityValue("u=\(String(format: "%.5f", u));dh=\(String(format: "%.3f", dh))")
                Text("血战到底 · 单机对战")
                    .font(.system(size: 14.5 * u, weight: .semibold))
                    .foregroundColor(Color(hex: 0xFFE9B8))
                    .shadow(color: Color.black.opacity(0.45), radius: 0, x: 0, y: 1.2 * u)
                    .position(x: 200 * u, y: (dh * 0.355 + 43) * u)
                Text("三家电脑 · 累计记分 · 12 位档案对手")
                    .font(.system(size: 10.5 * u))
                    .foregroundColor(Palette.muted)
                    .position(x: 200 * u, y: (dh * 0.355 + 63) * u)

                // 单机主按钮
                let by0 = dh * 0.50
                Button {
                    if model.runtimeReady {
                        model.startGame()
                    } else {
                        model.showToast(model.startupError ?? "Python 核心未就绪")
                    }
                } label: {
                    Text("单机对战")
                        .font(.system(size: 22 * u, weight: .bold))
                        .foregroundColor(Color(hex: 0x1D2A1C))
                }
                .buttonStyle(.plain)
                .frame(width: 216 * u, height: 58 * u)
                .background(
                    RoundedRectangle(cornerRadius: 16 * u, style: .continuous)
                        .fill(LinearGradient(colors: [Color(hex: 0xFFE8A6), Color(hex: 0xFFD77D),
                                                       Color(hex: 0xD9A541), Color(hex: 0xC18A2E)],
                                             startPoint: .top, endPoint: .bottom))
                )
                .overlay(
                    RoundedRectangle(cornerRadius: 16 * u, style: .continuous)
                        .stroke(Color(hex: 0xFFF0BE), lineWidth: 2 * u)
                )
                .overlay(
                    RoundedRectangle(cornerRadius: 10 * u, style: .continuous)
                        .fill(Color.white.opacity(0.13))
                        .frame(height: 12 * u)
                        .padding(.horizontal, 5 * u)
                        .padding(.top, 4 * u),
                    alignment: .top
                )
                .shadow(color: Color.black.opacity(0.35), radius: 8 * u, x: 0, y: 5 * u)
                .position(x: 200 * u, y: (by0 + 29) * u)
                .accessibilityIdentifier("home.start")

                // 联网入口（后续阶段；保留视觉位置并明确标注）
                let oy0 = by0 + 72
                Button {
                    model.showToast("联网对战将在后续版本开放；当前 0.7.0-ios.3 为单机版")
                } label: {
                    HStack(spacing: 6 * u) {
                        Text("联网对战")
                            .font(.system(size: 20 * u, weight: .bold))
                            .foregroundColor(Palette.gold.opacity(0.9))
                        Text("敬请期待")
                            .font(.system(size: 9.5 * u, weight: .semibold))
                            .foregroundColor(Palette.goldPale.opacity(0.8))
                            .padding(.horizontal, 6 * u)
                            .padding(.vertical, 2.5 * u)
                            .background(Capsule().fill(Color.black.opacity(0.18)))
                    }
                }
                .buttonStyle(.plain)
                .frame(width: 216 * u, height: 50 * u)
                .background(
                    RoundedRectangle(cornerRadius: 15 * u, style: .continuous)
                        .fill(LinearGradient(colors: [Color(hex: 0x2E8B62), Color(hex: 0x15553C)],
                                             startPoint: .top, endPoint: .bottom))
                )
                .overlay(
                    RoundedRectangle(cornerRadius: 15 * u, style: .continuous)
                        .stroke(Palette.gold.opacity(0.75), lineWidth: 1.8 * u)
                )
                .position(x: 200 * u, y: (oy0 + 25) * u)
                .accessibilityIdentifier("home.online")

                // 设置胶囊：难度 / 换三张 / 玩法说明
                let sy = oy0 + 50 + 16
                HomePill(label: "电脑难度：\(model.level.cn)", u: u, width: 140, height: 36,
                         active: true) {
                    model.cycleLevel()
                }
                .position(x: 200 * u, y: (sy + 18) * u)
                .accessibilityIdentifier("home.level")

                HomePill(label: "换三张：\(model.exchangeThree ? "开" : "关")", u: u,
                         width: 104, height: 36, active: model.exchangeThree) {
                    model.toggleExchangeThree()
                }
                .position(x: 144 * u, y: (sy + 44 + 18) * u)
                .accessibilityIdentifier("home.exchange")

                HomePill(label: "禁平胡：\(model.noPingHu ? "开" : "关")", u: u,
                         width: 104, height: 36, active: model.noPingHu) {
                    model.noPingHu.toggle()
                }
                .position(x: 256 * u, y: (sy + 44 + 18) * u)
                .accessibilityIdentifier("home.noPingHu")
                .accessibilityHint("零番不能接炮，自摸正常收分")

                HomePill(label: "对手设置", u: u, width: 104, height: 36, active: true) {
                    showOpponents = true
                }
                .position(x: 144 * u, y: (sy + 88 + 18) * u)
                .accessibilityIdentifier("home.opponents")

                HomePill(label: "玩法说明", u: u, width: 104, height: 36, active: true) {
                    showRules = true
                }
                .position(x: 256 * u, y: (sy + 88 + 18) * u)
                .accessibilityIdentifier("home.rules")

                // 底部说明 + 自检状态
                VStack(spacing: 3 * u) {
                    selftestLine(u: u)
                    Text("一桌三人不变 · 下一局按胡牌顺序轮庄")
                        .font(.system(size: 9 * u))
                        .foregroundColor(Palette.dim)
                    Text("v\(AppInfo.version) · 核心 \(AppInfo.coreVersion) · 契约 \(AppInfo.contractVersion)")
                        .font(.system(size: 9 * u))
                        .foregroundColor(Palette.dim)
                }
                .position(x: 200 * u, y: (dh - 36) * u)

                // 启动错误提示
                if let err = model.startupError {
                    VStack(alignment: .leading, spacing: 3 * u) {
                        Text("Python 核心未就绪")
                            .font(.system(size: 12 * u, weight: .bold))
                            .foregroundColor(Palette.negative)
                        Text(err)
                            .font(.system(size: 10 * u))
                            .foregroundColor(Palette.text)
                            .lineLimit(2)
                    }
                    .padding(.horizontal, 12 * u)
                    .padding(.vertical, 8 * u)
                    .frame(maxWidth: 340 * u, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10 * u, style: .continuous)
                        .fill(Color(hex: 0x4A1F1B, alpha: 0.94)))
                    .overlay(RoundedRectangle(cornerRadius: 10 * u, style: .continuous)
                        .stroke(Palette.negative.opacity(0.7), lineWidth: 1 * u))
                    .position(x: 200 * u, y: 64 * u)
                }
            }
            .frame(width: w, height: geo.size.height, alignment: .topLeading)
        }
        .sheet(isPresented: $showOpponents) { OpponentEditor() }
        .overlay(
            Group {
                if showRules {
                    RulesOverlay(isPresented: $showRules)
                }
            }
        )
    }

    @ViewBuilder
    private func selftestLine(u: CGFloat) -> some View {
        if let err = model.selftestError {
            Text("契约自检异常：\(err)")
                .font(.system(size: 9 * u))
                .foregroundColor(Palette.negative)
                .lineLimit(1)
        } else if let s = model.selftest {
            if s.ok {
                Text("契约自检通过 · \(s.passed)/\(s.passed + s.failed) 向量" + (s.bridge?.ok == true ? " + bridge 冒烟" : ""))
                    .font(.system(size: 9 * u, weight: .medium))
                    .foregroundColor(Color(hex: 0x9FE3BD))
            } else {
                Text("契约自检未通过 · passed=\(s.passed) failed=\(s.failed)")
                    .font(.system(size: 9 * u, weight: .medium))
                    .foregroundColor(Palette.negative)
            }
        } else if model.runtimeReady {
            Text("正在运行契约自检…")
                .font(.system(size: 9 * u))
                .foregroundColor(Palette.dim)
        }
    }
}

/// 首页小胶囊按钮：统一 140×36 设计尺寸、金边绿底。
struct HomePill: View {
    let label: String
    let u: CGFloat
    let width: CGFloat
    let height: CGFloat
    let active: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(label)
                .font(.system(size: 12.5 * u, weight: .semibold))
                .foregroundColor(active ? Palette.gold : Palette.muted)
                .frame(width: width * u, height: height * u)
                .background(Capsule().fill(active ? Color(hex: 0x204435, alpha: 0.60)
                                                   : Color(hex: 0x20332A, alpha: 0.53)))
                .overlay(Capsule().stroke(active ? Color(hex: 0xE8C477, alpha: 0.40)
                                                 : Color(hex: 0xE8C477, alpha: 0.30),
                                          lineWidth: 1.1 * u))
        }
        .buttonStyle(.plain)
    }
}
