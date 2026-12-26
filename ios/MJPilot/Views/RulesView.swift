//
//  RulesView.swift — 玩法说明浮层（文本口径与 Android 版一致，单机范围）。
//
//  说明正文用自绘滚动容器：拖拽偏移 + 裁剪。这样 ImageRenderer（macOS 主机截图）
//  与 iOS 真机都能稳定渲染同一份内容，不依赖平台 ScrollView。
//
import SwiftUI

private struct RulesHeightKey: PreferenceKey {
    static var defaultValue: CGFloat = 0
    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) {
        value = max(value, nextValue())
    }
}

struct RulesOverlay: View {
    @Binding var isPresented: Bool
    var initialOffset: CGFloat = 0

    private let rules: [(String, String)] = [
        ("血战到底", "四人各自为战，胡牌后继续打到三家胡牌或牌墙摸完。已胡玩家停手，其余玩家照常行牌。"),
        ("定缺", "开局先定缺：缺哪一门，缺门牌不能碰、杠；摸到缺门牌可暂留，但通常优先打出。花猪按规则赔付。"),
        ("换三张", "首页可开关，默认关。每局发牌后先各选3张同花色牌，四家按逆时针同时交换（交给下家），再进入定缺。"),
        ("番型与胡牌", "平胡0番（首页「平胡」开关默认关闭；关闭时只能以有番牌型胡牌）、大对子1番、清一色2番、七对2番、根+1番，封顶3番；自摸+1分。天胡/地胡、杠上开花、海底捞月等按规则加番。"),
        ("杠", "暗杠 2分/家，贴杠 1分/家，直杠 2分（点杠者付）；贴杠可被抢杠胡；杠上炮按规则转移杠分。"),
        ("一炮多响", "同一张弃牌可同时点炮给 2~3 家；点炮者分别赔付。下一局庄家按胡牌顺序/点炮者规则轮转。"),
        ("流局", "牌墙摸完且不足三家胡即流局。先查花猪（缺门牌未打完，8分/家），再查叫（未听者按听牌者理论最大番赔付，并退回本局不该保留的杠分）。"),
        ("操作", "点手牌选中，再点一次打出；新摸的牌在右侧留缝并描边。碰/杠/胡/过用屏幕下方按钮；不想操作可点右上角「托管」。"),
        ("响应窗口", "别人打出可碰/杠/胡的牌时弹出按钮并倒计时 8 秒；超时自动过。点「胡」优先于碰/杠。"),
        ("结算与回看", "结算摘要显示名次、本局得失、累计分、胡牌番型与四家牌面；「结算详情」逐笔列出谁给谁多少分；「终局牌桌」可回看终局牌面，再返回结算。"),
        ("断点恢复", "每次动作后会自动把完整会话写入 App 私有沙盒；进程被系统回收后重新打开会恢复上一局。主动返回大厅会清掉当前牌局（与 Android 一致）。"),
        ("范围说明", "本版支持单机与联网房间对战；规则、番型、计分、AI 全部由内嵌 CPython 的 mjpilot 核心提供，iOS 侧不复制算法。联网大厅由首页「联网对战」进入。")
    ]

    var body: some View {
        GeometryReader { geo in
            let w = max(1, geo.size.width)
            let h = max(1, geo.size.height)
            let u = w / 400
            ZStack {
                Color.black.opacity(0.64)
                VStack(spacing: 0) {
                    Text("玩法说明")
                        .font(Typography.serif(21 * u))
                        .foregroundColor(Palette.gold)
                        .padding(.top, 20 * u)
                    Text("四川麻将 · 血战到底 · 手机单机版")
                        .font(.system(size: 10.5 * u))
                        .foregroundColor(Palette.muted)
                        .padding(.top, 4 * u)
                    RulesContentScroller(sections: rules, u: u, initialOffset: initialOffset)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                    Button {
                        isPresented = false
                    } label: {
                        Text("知道了")
                            .font(.system(size: 15 * u, weight: .bold))
                            .foregroundColor(Palette.gold)
                            .frame(width: 170 * u, height: 40 * u)
                            .background(Capsule().fill(Color(hex: 0x204435, alpha: 0.75)))
                            .overlay(Capsule().stroke(Color(hex: 0xE8C477, alpha: 0.65), lineWidth: 1.3 * u))
                    }
                    .buttonStyle(.plain)
                    .padding(.vertical, 12 * u)
                    .accessibilityIdentifier("rules.close")
                }
                .frame(width: 356 * u, height: min(h - 30 * u, 664 * u))
                .background(
                    RoundedRectangle(cornerRadius: 18 * u, style: .continuous)
                        .fill(Palette.panel)
                )
                .overlay(
                    RoundedRectangle(cornerRadius: 18 * u, style: .continuous)
                        .stroke(Palette.gold, lineWidth: 1.8 * u)
                )
                .shadow(color: Color.black.opacity(0.5), radius: 16 * u, x: 0, y: 8 * u)
                .position(x: w / 2, y: h / 2)
            }
            .frame(width: w, height: h)
            .ignoresSafeArea()
        }
    }
}

private struct RulesContentScroller: View {
    let sections: [(String, String)]
    let u: CGFloat
    let initialOffset: CGFloat

    @State private var offset: CGFloat
    @State private var dragStart: CGFloat = 0
    @State private var contentH: CGFloat = 0

    init(sections: [(String, String)], u: CGFloat, initialOffset: CGFloat) {
        self.sections = sections
        self.u = u
        self.initialOffset = initialOffset
        _offset = State(initialValue: initialOffset)
    }

    var body: some View {
        GeometryReader { viewport in
            let maxOff = max(0, contentH - viewport.size.height)
            let current = min(max(0, offset), maxOff)
            ZStack(alignment: .bottom) {
                VStack(alignment: .leading, spacing: 10 * u) {
                    ForEach(Array(sections.enumerated()), id: \.offset) { _, rule in
                        VStack(alignment: .leading, spacing: 3 * u) {
                            Text(rule.0)
                                .font(.system(size: 13 * u, weight: .bold))
                                .foregroundColor(Palette.gold)
                            Text(rule.1)
                                .font(.system(size: 11.5 * u))
                                .foregroundColor(Palette.text)
                                .lineSpacing(3 * u)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
                .padding(.horizontal, 20 * u)
                .padding(.top, 14 * u)
                .padding(.bottom, 26 * u)
                .frame(maxWidth: .infinity, alignment: .topLeading)
                .background(
                    GeometryReader { g in
                        Color.clear.preference(key: RulesHeightKey.self, value: g.size.height)
                    }
                )
                .offset(y: -current)

                if maxOff > 0.5 {
                    Text(current >= maxOff - 1 ? "已到底部" : "上下滑动查看全部")
                        .font(.system(size: 8.8 * u))
                        .foregroundColor(Palette.gold)
                        .padding(.horizontal, 12 * u)
                        .padding(.vertical, 4 * u)
                        .background(Capsule().fill(Palette.panel.opacity(0.96)))
                        .overlay(Capsule().stroke(Color(hex: 0xE8C477, alpha: 0.55), lineWidth: 0.8 * u))
                        .padding(.bottom, 5 * u)
                        .allowsHitTesting(false)
                }
            }
            .frame(width: viewport.size.width, height: viewport.size.height, alignment: .topLeading)
            .clipped()
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 8)
                    .onChanged { value in
                        offset = min(max(0, dragStart - value.translation.height), maxOff)
                    }
                    .onEnded { _ in dragStart = offset }
            )
            .onPreferenceChange(RulesHeightKey.self) { newH in
                contentH = newH
                let limit = max(0, newH - viewport.size.height)
                if offset > limit { offset = limit }
                if dragStart > limit { dragStart = limit }
            }
        }
    }
}
