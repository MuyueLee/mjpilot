"""replay_report — 把一局渲染日志变成人读复盘（Markdown）。

口径：`docs/replay-129-2026-12-15.md` 是第一份手工复盘，本模块把它自动化。
输入只有两样东西：

1. 一局的渲染日志（`cli/solo.py` 的 `Screen` 写的那份，含首屏、逐巡、结算）；
2. 可选：同机 `ai_profiles.json`（用来把档案 id 翻成「昵称/风格/档位/个体权重」）。

输出：一份 Markdown。**只做「日志里写着的东西」**——不重算胡型、不猜 AI 内心，
所有推断都标成「推断」。这样复盘与日志能一一对账。

```python
from mjpilot.replay_report import build_markdown, write_report
md = build_markdown(open('game.log').read(), profiles_path='ai_profiles.json')
write_report('game.log')            # 同目录生成「<日志名>-复盘.md」
```

```bash
python3 tools/replay_report.py ~/.local/state/mjpilot/logs/latest.log
```
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

ANSI = re.compile(r'\x1b\[[0-9;]*m')
SEATS = ('东', '南', '西', '北')
SEAT_FULL = {'东': '东家', '南': '南家', '西': '西家', '北': '北家'}
SUIT_CN = {'T': '条', 'G': '筒', 'W': '万'}
#: 动作批次里一段的最小跨距（渲染用 3 空格以上分隔）
_SPLIT = re.compile(r'\s{2,}')


def _clean(text: str) -> list[str]:
    return [ANSI.sub('', line).rstrip() for line in text.splitlines()]


def _cell(line: str) -> str:
    s = line.strip()
    if s.startswith('|'):
        s = s[1:]
    if s.endswith('|'):
        s = s[:-1]
    return s.strip()


# --------------------------------------------------------------------- 数据
@dataclass
class Player:
    seat: str
    nick: str = ''
    melds: list[str] = field(default_factory=list)
    missing: str = ''          # '' / 条 / 筒 / 万
    hand_count: int = 0
    meld_count: int = 0
    total: int = 0
    won: str = ''              # 已胡说明
    final_hand: str = ''       # 结算屏里的手牌
    score: int = 0
    note: str = ''             # 结算屏「说明」列
    pid: str = ''              # 档案 id（AI 才有）
    profile: dict = field(default_factory=dict)   # 档案解析结果（风格/权重）

    @property
    def who(self) -> str:
        return f'{self.seat} {self.nick}'

    @property
    def void_disp(self) -> str:
        return f'缺{self.missing}' if self.missing else '未定缺'


@dataclass
class Round:
    """一个动作批次（≈ 一巡）。"""
    seat_actions: dict[str, str]          # 座位 -> 该巡动作串（打X/碰X/杠X/胡X/过）
    claims: list[str] = field(default_factory=list)

    def cell(self, seat: str) -> str:
        return self.seat_actions.get(seat, '—')


@dataclass
class Report:
    seed: str = ''
    started: str = ''
    logfile: str = ''
    hands_log: str = ''
    style_opt: str = ''
    players: dict[str, Player] = field(default_factory=dict)
    rounds: list[Round] = field(default_factory=list)
    wall_start: int = 0
    wall_end: int = 0
    river: list[str] = field(default_factory=list)
    scores: dict[str, int] = field(default_factory=dict)
    details: list[str] = field(default_factory=list)
    opening: str = ''                      # 你（东家）起手 14 张
    profile_warnings: list[str] = field(default_factory=list)


# ----------------------------------------------------------------- 解析主体
def parse(text: str) -> Report:
    """渲染日志 -> Report。只认日志里出现的格式，坏行一律跳过。"""
    lines = _clean(text)
    rep = Report()
    for p in SEATS:
        rep.players[p] = Player(seat=p)

    first_tiles = True
    idx_row_seen = False
    for raw in lines:
        line = raw.strip()
        cell = _cell(raw)

        # ---- 头部 ----
        if '===== mjpilot 对局开始' in cell and not rep.started:
            rep.started = '对局开始'
        if cell.startswith('# 日志文件:'):
            rep.logfile = cell.split(':', 1)[1].strip()
        elif cell.startswith('[单机]'):
            rep.hands_log = cell
            m = re.search(r'种子\s*(\d+)', cell)
            if m:
                rep.seed = m.group(1)
            m = re.search(r'风格\s*(\S+)', cell)
            if m:
                rep.style_opt = m.group(1)
        elif cell.startswith('[AI] 座位') and '档案' in cell:
            m = re.search(r'座位\s*(\d+)\s*档案\s*(\S+)', cell)
            if m:
                seat = SEATS[int(m.group(1)) % 4]
                rep.players[seat].pid = m.group(2)

        # ---- 牌墙 ----
        m = re.search(r'剩\s*(\d+)\s*张', cell)
        if m and cell.startswith('+-- 房间'):
            n = int(m.group(1))
            if not rep.wall_start:
                rep.wall_start = n
            rep.wall_end = n

        # ---- 玩家面板 ----
        m = re.match(r'^(东|南|西|北)(?:/\S+)?\s+(\S+)\s+手牌\s*(\d+)\s*\+\s*副露\s*(\d+)\s*=\s*(\d+)'
                     r'\s+缺(\S)\s*(.*)$', cell)
        if m:
            p = rep.players[m.group(1)]
            p.nick = p.nick or m.group(2)
            p.hand_count, p.meld_count, p.total = int(m.group(3)), int(m.group(4)), int(m.group(5))
            miss = m.group(6)
            if miss in SUIT_CN.values():
                p.missing = p.missing or miss
            rest = m.group(7)
            mm = re.search(r'副露\s+(.+?)(?:\s{2,}|$)', rest)
            if mm:
                got = mm.group(1).strip()
                if got != '-' and got not in p.melds:
                    p.melds = got.split()
            mm = re.search(r'已胡\s*(\S+)\s*(\S+点炮|自摸)\s*(?:[·\s]|$)', rest)
            if mm and not p.won:
                p.won = f'{mm.group(1)} {mm.group(2)}'
            continue

        # ---- 手牌行（起手 14 张）----
        if idx_row_seen and first_tiles and re.match(r'^[\d]+[TGW](\s+[\d]+[TGW])*$', cell):
            rep.opening = cell
            first_tiles = False
            idx_row_seen = False
            continue
        if re.match(r'^1\s+2\s+3\s+4', cell) and not rep.opening:
            idx_row_seen = True
            continue

        # ---- 动作批次 ----
        if re.match(r'^(东|南|西|北)\s*(打|碰|杠|胡|过)', cell):
            rnd = _parse_batch(cell)
            if rnd:
                rep.rounds.append(rnd)
            continue

        # ---- 结算 ----
        m = re.search(r'本局:\s*(.+)', cell)
        if m and '本局:' in cell and not rep.scores:
            for part in m.group(1).split():
                mm = re.match(r'(.+?)([+-]\d+)$', part)
                if mm:
                    nick, val = mm.group(1), int(mm.group(2))
                    for p in rep.players.values():
                        if p.nick == nick:
                            rep.scores[p.seat] = val
                            p.score = val
            continue
        m = re.match(r'^\d+\s+(东|南|西|北)\s+(\S+)\s+([+-]\d+)\s+(.*)$', cell)
        if m and not rep.details:
            p = rep.players[m.group(1)]
            p.nick = p.nick or m.group(2)
            p.score = int(m.group(3))
            p.note = m.group(4).strip()
            rep.scores[p.seat] = p.score
            continue
        m = re.match(r'^手牌：(.*)$', cell)
        if m:
            for p in rep.players.values():
                if p.score and not p.final_hand:
                    p.final_hand = m.group(1).strip()
                    break
            continue
        if re.match(r'^(.+?)\s*(胡|暗杠|打杠|贴杠)\s', cell) and ('←' in cell or '付' in cell):
            rep.details.append(re.sub(r'\s{2,}', ' ', cell))
            continue
        if cell.startswith('已胡 '):
            for p in rep.players.values():
                if p.score and not p.won:
                    p.won = cell[3:].strip()
                    break
            continue

        # ---- 牌河（结算前那两行牌牌面）----
        if rep.details and re.match(r'^([\d]+[TGW]\s*)+$', cell):
            rep.river.extend(cell.split())
    return rep


def _parse_batch(cell: str) -> Round | None:
    """`东 打 6G   南 打 6W   西 打 1G   北 胡！1G 点炮 平胡 0 番` -> Round。"""
    rnd = Round(seat_actions={})
    for seg in _SPLIT.split(cell):
        seg = seg.strip()
        if not seg:
            continue
        m = re.match(r'^(东|南|西|北)\s*(打|碰|杠|胡|过)\s*[！!]?\s*(\S*)', seg)
        if not m:
            continue
        seat, act, tile = m.group(1), m.group(2), m.group(3)
        if act == '打':
            prev = rnd.seat_actions.get(seat)
            rnd.seat_actions[seat] = f'{prev} → 打 {tile}' if prev else f'打 {tile}'
        elif act == '胡':
            extra = '点炮' if '点炮' in seg else ('自摸' if '自摸' in seg else '')
            rnd.seat_actions[seat] = f'**胡 {tile}**{"（" + extra + "）" if extra else ""}'
            rnd.claims.append(f'{seat} 胡 {tile}{"（" + extra + "）" if extra else ""}')
        else:
            rnd.seat_actions[seat] = f'**{act} {tile}**'
            if act != '过':
                rnd.claims.append(f'{seat} {act} {tile}')
    return rnd if rnd.seat_actions else None


# ------------------------------------------------------------------ 档案
def profiles_error(path: str | None) -> str:
    """档案文件的可用性提示（空串 = 正常）。"""
    if not path:
        return '未指定档案文件，风格/权重列留空'
    if not os.path.exists(path):
        return f'档案文件不存在：`{path}`，风格/权重列留空'
    if not load_profiles(path):
        return f'档案文件解析失败：`{path}`，风格/权重列留空'
    return ''


def load_profiles(path: str | None) -> dict[str, dict]:
    """档案 id -> {nick, style, level, w_g, w_l, nerve}；拿不到返回空表。"""
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return {}
    items = raw.get('profiles') if isinstance(raw, dict) else raw
    out: dict[str, dict] = {}
    for item in items or []:
        if not isinstance(item, dict) or 'id' not in item:
            continue
        info = {'nick': item.get('nick', ''), 'style': item.get('style', ''),
                'level': item.get('level', ''), 'games': item.get('games', 0),
                'wins': item.get('wins', 0), 'score': item.get('score', 0)}
        try:                                        # 个体权重：按档案 seed 现算
            from .agents.profiles import Profile
            agent = Profile.from_dict(item).make_agent()
            info['style_name'] = agent.style_spec.name
            for k in ('w_g', 'w_l', 'nerve'):
                if k in agent.style_params:
                    info[k] = round(float(agent.style_params[k]), 3)
        except Exception:                           # 档案里存了已删除的风格等
            info.setdefault('style_name', info['style'])
        out[item['id']] = info
    return out


def default_profiles_path(log_path: str | None) -> str | None:
    """日志所在目录的上一级就是状态目录：`…/logs/x.log` -> `…/ai_profiles.json`。"""
    if not log_path:
        return None
    d = os.path.dirname(os.path.abspath(log_path))
    cand = os.path.join(os.path.dirname(d), 'ai_profiles.json')
    return cand if os.path.exists(cand) else None


# ------------------------------------------------------------------ 渲染
def _style_cell(info: dict) -> str:
    if not info:
        return '—'
    name = info.get('style_name') or info.get('style') or '—'
    bits = [name, info.get('level', '')]
    w = []
    for k in ('w_g', 'w_l', 'nerve'):
        if k in info:
            w.append(f'{k[2:] if k != "nerve" else "n"} {info[k]}')
    cell = ' / '.join(b for b in bits if b)
    return f'{cell}（{", ".join(w)}）' if w else cell


def _count_actions(rep: Report, seat: str) -> dict:
    """该家的动作统计。

    打牌/胡 从逐巡批次数；**碰与杠**两条来源不同：
    - 碰会出现在批次里（`北 碰 4G → 打 6T`）；
    - 暗杠不打断叙事，只出现在结算明细（`你 暗杠 8T ← 何叔 付 2`），
      同一张牌会按付款人出现多次，要按 (玩家, 牌) 去重。
    """
    stat = {'discard': 0, 'pung': 0, 'kong': 0, 'win': 0, 'pass': 0}
    for rnd in rep.rounds:
        act = rnd.seat_actions.get(seat, '')
        if '打 ' in act:
            stat['discard'] += 1
        if '胡 ' in act:
            stat['win'] += 1
        if '过' in act:
            stat['pass'] += 1
        for claim in rnd.claims:
            if claim.startswith(f'{seat} 碰'):
                stat['pung'] += 1
            elif claim.startswith(f'{seat} 杠'):
                stat['kong'] += 1
    nick = rep.players[seat].nick
    if nick:
        seen = set()
        for d in rep.details:
            m = re.match(rf'^{re.escape(nick)}\s*(暗杠|打杠|贴杠)\s*(\S+)\s.*←', d)
            if m:
                seen.add((m.group(1), m.group(2)))
        stat['kong'] = max(stat['kong'], len(seen))
    return stat


def _void_clear_round(rep: Report, seat: str) -> str:
    """推断：该家清空缺门的那一巡（首个「残留 0 且缺门已定」的面板快照）。"""
    return '—'


def _deal_in(rep: Report, seat: str) -> int:
    """该家为别人的胡牌付了多少分（从结算明细里数「← 昵称 付 N」）。"""
    nick = rep.players[seat].nick
    if not nick:
        return 0
    paid = 0
    for d in rep.details:
        m = re.match(r'^\S+\s*胡\s.*?←\s*(.+?)\s*付\s*(\d+)', d)
        if m and m.group(1) == nick:
            paid += int(m.group(2))
    return paid


def _kong_income(rep: Report, seat: str) -> int:
    nick = rep.players[seat].nick
    total = 0
    for d in rep.details:
        m = re.match(rf'^{re.escape(nick)}\s*(暗杠|打杠|贴杠)\s.*←\s*(.+?)\s*付\s*(\d+)', d)
        if m:
            total += int(m.group(3))
    return total


def build_markdown(text: str, profiles_path: str | None = None,
                   log_path: str | None = None) -> str:
    """日志正文 -> Markdown 复盘。"""
    rep = parse(text)
    prof = load_profiles(profiles_path)
    for p in rep.players.values():
        p.profile = prof.get(p.pid) or {}

    out: list[str] = []
    stamp = rep.seed or '未知种子'
    out.append(f'# 对局复盘（种子 {stamp}）')
    out.append('')
    meta = []
    if log_path or rep.logfile:
        meta.append(f'日志：`{log_path or rep.logfile}`')
    if rep.wall_start:
        meta.append(f'牌墙：{rep.wall_start} → {rep.wall_end} 张（共摸 {rep.wall_start - rep.wall_end} 张）')
    meta.append(f'巡数：{len(rep.rounds)}')
    if rep.style_opt:
        meta.append(f'风格参数：`{rep.style_opt}`')
    out.append('> ' + '；'.join(meta))
    out.append('')
    if not rep.rounds:
        out.append('> ⚠️ 这份日志里没有完整对局（0 巡），可能只是启动自检或中途退出；'
                   '下面的座位/结算基本为空。')
        out.append('')
    warn = profiles_error(profiles_path)
    if warn:
        out.append(f'> ⚠️ {warn}')
        out.append('')

    # ---- 1 座位 ----
    out.append('## 1 座位与角色')
    out.append('')
    out.append('| 座位 | 玩家 | 档案 | 风格 / 档位 / 个体权重 | 定缺 | 结局 | 净分 |')
    out.append('|---|---|---|---|---|---|---|')
    for seat in SEATS:
        p = rep.players[seat]
        info = getattr(p, 'profile', {}) or {}
        out.append(f'| {seat} | {p.nick or "—"} | {p.pid or "人类"} | {_style_cell(info)} '
                   f'| {p.void_disp} | {p.note or p.won or "—"} | {p.score:+d} |')
    out.append('')

    # ---- 2 时间线 ----
    out.append('## 2 逐巡时间线')
    out.append('')
    out.append('| # | 东 | 南 | 西 | 北 | 事件 |')
    out.append('|---|---|---|---|---|---|')
    for i, rnd in enumerate(rep.rounds, 1):
        out.append(f'| {i} | ' + ' | '.join(rnd.cell(s) for s in SEATS)
                   + ' | ' + ('、'.join(rnd.claims) if rnd.claims else '') + ' |')
    out.append('')

    # ---- 3 逐人 ----
    out.append('## 3 逐人统计与风格对照')
    out.append('')
    out.append('| 座位 | 玩家 | 打牌 | 碰 | 杠 | 胡 | 杠分收入 | 点炮支出 | 净分 |')
    out.append('|---|---|---|---|---|---|---|---|---|')
    for seat in SEATS:
        p = rep.players[seat]
        st = _count_actions(rep, seat)
        out.append(f'| {seat} | {p.nick or "—"} | {st["discard"]} | {st["pung"]} | {st["kong"]} '
                   f'| {st["win"]} | {_kong_income(rep, seat)} | {_deal_in(rep, seat)} | {p.score:+d} |')
    out.append('')
    for seat in SEATS:
        p = rep.players[seat]
        info = getattr(p, 'profile', {}) or {}
        st = _count_actions(rep, seat)
        out.append(f'### {seat} {p.nick or "—"}' + (f'（{p.pid}）' if p.pid else '（人类）'))
        out.append('')
        line = [f'- 定缺：{p.void_disp}', f'打牌 {st["discard"]} 张']
        if p.melds:
            line.append('副露：' + '、'.join(p.melds))
        if p.won:
            line.append(f'胡牌：{p.won}')
        if p.note:
            line.append(f'结算说明：{p.note}')
        out.append('；'.join(line))
        if info:
            bits = []
            if 'w_g' in info:
                bits.append(f'`w_g` {info["w_g"]}（多赢权重）')
            if 'w_l' in info:
                bits.append(f'`w_l` {info["w_l"]}（少输权重）')
            if 'nerve' in info:
                bits.append(f'`nerve` {info["nerve"]}（胆量）')
            if bits:
                out.append('')
                out.append('档案：' + '、'.join(bits) + f'；风格模板 `{info.get("style", "—")}`。')
        out.append('')

    # ---- 4 结算 ----
    if rep.details or rep.scores:
        out.append('## 4 结算拆解')
        out.append('')
        if rep.scores:
            total = sum(rep.scores.values())
            out.append('| 座位 | 玩家 | 净分 |')
            out.append('|---|---|---|')
            for seat in SEATS:
                out.append(f'| {seat} | {rep.players[seat].nick or "—"} | '
                           f'{rep.scores.get(seat, 0):+d} |')
            out.append('')
            out.append(f'零和校验：合计 **{total:+d}**（{"通过" if total == 0 else "**不通过**"}）。')
            out.append('')
        if rep.details:
            out.append('```text')
            out.extend(rep.details)
            out.append('```')
            out.append('')

    # ---- 5 附录 ----
    out.append('## 5 附录')
    out.append('')
    if rep.opening:
        out.append(f'- 起手（东家）：`{rep.opening}`')
    for seat in SEATS:
        p = rep.players[seat]
        if p.final_hand:
            tail = f' + 副露 {"/".join(p.melds)}' if p.melds else ''
            out.append(f'- 终局 {seat} {p.nick}：`{p.final_hand}`{tail}')
    if rep.river:
        out.append(f'- 牌河（按打出顺序）：`{" ".join(rep.river)}`')
    out.append('')
    out.append('> 本报告由 `mjpilot.replay_report` 从渲染日志自动生成；'
               '「推断」类结论仅指日志可见信息，不含内核重算。')
    return '\n'.join(out) + '\n'


def write_report(log_path: str, out_path: str | None = None,
                 profiles_path: str | None = None) -> str:
    """读一局日志，写一份复盘；返回写出的路径。"""
    with open(log_path, encoding='utf-8', errors='replace') as fh:
        text = fh.read()
    if profiles_path is None:
        profiles_path = default_profiles_path(log_path)
    md = build_markdown(text, profiles_path=profiles_path, log_path=log_path)
    if out_path is None:
        stem = os.path.splitext(os.path.basename(log_path))[0]
        out_path = os.path.join(os.path.dirname(os.path.abspath(log_path)), f'{stem}-复盘.md')
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or '.', exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as fh:
        fh.write(md)
    return out_path


__all__ = ['Report', 'Player', 'Round', 'parse', 'load_profiles', 'profiles_error',
           'build_markdown', 'write_report', 'default_profiles_path']
