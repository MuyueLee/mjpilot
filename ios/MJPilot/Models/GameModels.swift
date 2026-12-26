//
//  GameModels.swift — mjpilot.bridge 的 mobile-view/v1 状态 JSON 的 Swift 映射。
//
//  这里只有数据模型和展示辅助函数；不含规则、番型、计分、AI 或状态机。
//  所有对局状态都由内嵌 CPython 的 mjpilot.bridge 生成。
//
import Foundation

struct GameState: Codable, Equatable {
    let ok: Bool
    let contractVersion: String
    let coreVersion: String
    let version: String
    let round: Int
    let dealer: Int
    let wallLeft: Int
    let phase: String
    let turn: Int
    let over: Bool
    let settled: Bool
    let aiOnly: Bool
    let totals: [Int]
    let players: [PlayerInfo]
    let me: OwnInfo
    let hand: [Int]
    let drawn: Int
    let actions: [String]
    let window: WindowInfo?
    let kongs: [KongOption]
    let river: [[Int]]
    let lastDiscard: LastDiscard?
    let message: String
    let messages: [String]
    let settle: SettleInfo?

    enum CodingKeys: String, CodingKey {
        case ok
        case contractVersion = "contract_version"
        case coreVersion = "core_version"
        case version, round, dealer
        case wallLeft = "wall_left"
        case phase, turn, over, settled
        case aiOnly = "ai_only"
        case totals, players, me, hand, drawn, actions, window, kongs, river
        case lastDiscard = "last_discard"
        case message, messages, settle
    }
}

struct PlayerInfo: Codable, Equatable {
    var avatar: String? = nil
    let seat: Int
    let nick: String
    let handCount: Int
    let missing: Int
    let won: Bool
    let winTile: Int
    let winFrom: Int
    let melds: [MeldInfo]
    let score: Int

    enum CodingKeys: String, CodingKey {
        case seat, nick
        case handCount = "hand_count"
        case avatar, missing, won
        case winTile = "win_tile"
        case winFrom = "win_from"
        case melds, score
    }
}

struct OwnInfo: Codable, Equatable {
    let seat: Int
    let nick: String
    let handCount: Int
    let missing: Int
    let residue: Int
    let melds: [MeldInfo]
    let suitCounts: [Int]

    enum CodingKeys: String, CodingKey {
        case seat, nick
        case handCount = "hand_count"
        case missing, residue, melds
        case suitCounts = "suit_counts"
    }
}

struct MeldInfo: Codable, Equatable, Hashable {
    let kind: String
    let kindCn: String
    let tile: Int
    let from: Int

    enum CodingKeys: String, CodingKey {
        case kind
        case kindCn = "kind_cn"
        case tile, from
    }

    var tileCount: Int { kind == "pung" ? 3 : 4 }
    var label: String {
        switch kind {
        case "pung": return "碰"
        case "kong_an": return "暗杠"
        case "kong_add": return "贴杠"
        case "kong_direct": return "打杠"
        default: return kindCn
        }
    }
}

struct WindowInfo: Codable, Equatable {
    let tile: Int
    let from: Int
    let left: Int
}

struct KongOption: Codable, Equatable, Hashable {
    let kind: String
    let tile: Int
    var label: String { kind == "kong_an" ? "暗杠" : "贴杠" }
}

struct LastDiscard: Codable, Equatable {
    let seat: Int
    let tile: Int
}

struct SettleInfo: Codable, Equatable {
    let delta: [String: Int]
    let totals: [Int]
    let liuju: Bool
    let nextDealer: Int
    let pigs: [Int]
    let callers: [String: Int]
    let noCall: [Int]
    let wins: [WinInfo]
    let rows: [SettleRow]
    let ledger: [LedgerEntry]

    enum CodingKeys: String, CodingKey {
        case delta, totals, liuju
        case nextDealer = "next_dealer"
        case pigs, callers
        case noCall = "no_call"
        case wins, rows, ledger
    }
}

struct WinInfo: Codable, Equatable {
    let seat: Int
    let tile: Int
    let types: [String]
    let fan: Int
    let selfdraw: Bool
    let from: Int
}

struct SettleRow: Codable, Equatable {
    let seat: Int
    let nick: String
    let delta: Int
    let desc: String
    let won: Bool
    let melds: [MeldInfo]
    let hand: [Int]
    let handCount: Int
    let missing: Int

    enum CodingKeys: String, CodingKey {
        case seat, nick, delta, desc, won, melds, hand
        case handCount = "hand_count"
        case missing
    }
}

struct LedgerEntry: Codable, Equatable {
    let from: Int
    let to: Int
    let points: Int
    let kind: String
    let reason: String
}

// MARK: - 联网对战（服务端 mobile online bridge 的视图）

/// 联网大厅/房间/对战的统一信封；`table` 与单机状态同构，因此牌桌页直接复用。
struct OnlineSnapshot: Codable, Equatable {
    let stage: String
    let connected: Bool
    let error: String
    let info: String
    let you: Int
    let room: OnlineRoom?
    let hall: [OnlineHallRoom]
    let cumulative: [Int]
    let table: GameState?
}

struct OnlineRoom: Codable, Equatable {
    let id: String
    let status: String
    let you: Int
    let seats: [OnlineSeat]
    let gameId: String

    enum CodingKeys: String, CodingKey {
        case id, status, you, seats
        case gameId = "game_id"
    }

    var isOwner: Bool { you == 0 }
}

struct OnlineSeat: Codable, Equatable, Identifiable {
    let seat: Int
    let nick: String
    let ready: Bool
    let trust: Bool
    let online: Bool
    var id: Int { seat }
}

struct OnlineHallRoom: Codable, Equatable, Identifiable {
    let room: String
    let status: String
    let players: Int
    let size: Int
    let full: Bool
    let owner: String
    let round: Int
    var id: String { room }
}

// MARK: - 展示辅助（纯读取）

extension GameState {
    var isExchangeTurn: Bool {
        !settled && phase == "exchange" && actions.contains("exchange")
    }
    var isMissTurn: Bool {
        !settled && phase == "miss" && actions.contains("miss")
    }
    /// 自己可出牌（或可自摸/杠）的行牌回合。
    var isOwnPlayTurn: Bool {
        !settled && phase == "play" && actions.contains("discard")
    }
    /// 需要人类在响应窗口做决定。
    var hasHumanWindow: Bool {
        !settled && window != nil && actions.contains("pass")
    }
    var canSelfWin: Bool { actions.contains("win") && !hasHumanWindow }
    var canSelfKong: Bool {
        !hasHumanWindow && (actions.contains("kong_an") || actions.contains("kong_add"))
    }
    var hasAnySelfAction: Bool { canSelfWin || canSelfKong }

    var mePlayer: PlayerInfo {
        players.first(where: { $0.seat == 0 }) ?? PlayerInfo(
            seat: 0, nick: "你", handCount: me.handCount, missing: me.missing,
            won: false, winTile: -1, winFrom: -1, melds: me.melds, score: 0)
    }

    func player(_ seat: Int) -> PlayerInfo? {
        players.first(where: { $0.seat == seat })
    }

    var displayRoundWall: String {
        "第 \(round) 局 · 剩 \(wallLeft) 张"
    }

    /// 响应按钮（胡 / 杠 / 碰 / 过），按 Android 的顺序。
    var responseOptions: [String] {
        guard hasHumanWindow else { return [] }
        var out: [String] = []
        if actions.contains("win") { out.append("win") }
        if actions.contains("kong_direct") { out.append("kong_direct") }
        if actions.contains("pung") { out.append("pung") }
        if actions.contains("pass") { out.append("pass") }
        return out
    }

    /// 自身回合按钮（胡 / 杠）。
    var selfOptions: [String] {
        guard !settled, !hasHumanWindow, isOwnPlayTurn else { return [] }
        var out: [String] = []
        if actions.contains("win") { out.append("win") }
        if canSelfKong { out.append("__kong__") }
        return out
    }

    /// 排名：按本局得失从高到低，同分按座位稳定排序。
    var rankedSettleRows: [SettleRow] {
        guard let settle else { return [] }
        return settle.rows.sorted {
            $0.delta != $1.delta ? $0.delta > $1.delta : $0.seat < $1.seat
        }
    }
}

extension SettleInfo {
    func win(for seat: Int) -> WinInfo? { wins.first(where: { $0.seat == seat }) }
    func winningTile(for seat: Int) -> Int? {
        guard let w = win(for: seat), w.tile >= 0, w.tile < 27 else { return nil }
        return w.tile
    }
    /// 得分往来条目：按「收/付 + 对方 + 原因」合并，保留首次出现顺序（与 Android 一致）。
    func entries(for seat: Int, rows: [SettleRow], mySeat: Int = 0) -> [LedgerEntry] {
        var order: [String] = []
        var merged: [String: LedgerEntry] = [:]
        for it in ledger where it.points != 0 {
            let incoming: Bool
            let other: Int
            if it.to == seat {
                incoming = true
                other = it.from
            } else if it.from == seat {
                incoming = false
                other = it.to
            } else {
                continue
            }
            let key = "\(incoming ? "I" : "O")|\(other)|\(it.reason)"
            if let old = merged[key] {
                merged[key] = LedgerEntry(from: old.from, to: old.to, points: old.points + it.points,
                                          kind: old.kind, reason: old.reason)
            } else {
                order.append(key)
                merged[key] = LedgerEntry(from: it.from, to: it.to, points: it.points,
                                          kind: it.kind, reason: it.reason)
            }
        }
        return order.compactMap { merged[$0] }
    }
}

extension GameState {
    func seatLabel(_ seat: Int, rows: [SettleRow]? = nil, mySeat: Int = 0) -> String {
        if seat == mySeat { return "你" }
        if let r = (rows ?? settle?.rows ?? []).first(where: { $0.seat == seat }), !r.nick.isEmpty {
            return r.nick
        }
        if let p = player(seat) { return p.nick }
        return Seat.cn[(seat % 4 + 4) % 4]
    }
}

/// 牌名的展示格式，与 CLI/Android 一致：1条 / 2筒 / 3万。
enum TileNaming {
    static func name(_ tile: Int) -> String {
        guard (0..<27).contains(tile) else { return "?" }
        return "\(tile % 9 + 1)\(Suit.cn[tile / 9])"
    }
}
