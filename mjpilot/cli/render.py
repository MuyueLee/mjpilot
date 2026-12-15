"""对局渲染：纯函数，输入 view dict 输出行列表。"""
from .width import pad, wrap_items, dwidth, fit
from ..core.tiles import SUIT_LETTER, TILE_TYPES
from . import color

SUIT_CN = '条筒万'

SUIT_COLOR = {0: 'green', 1: 'cyan', 2: 'red'}   # 条=绿 筒=青(蓝) 万=红


def tile_txt(t: int) -> str:
    return f"{t % 9 + 1}{SUIT_LETTER[t // 9]}"


def tile_colored(t: int, dim: bool = False) -> str:
    """牌名按花色上色；缺门等「重点之外」的牌用 dim 压暗。"""
    text = tile_txt(t)
    if not color.enabled():
        return text
    return color.paint(text, 'dim', SUIT_COLOR[t // 9]) if dim else color.paint(text, SUIT_COLOR[t // 9])

def tile_art(t: int) -> list[str]:
    """11×6 纯 ASCII 牌面：上排点数、下排花色。"""
    n = t % 9 + 1
    letter = SUIT_LETTER[t // 9]
    return [
        ' __________',
        ' |        |',
        ' |   %d    |' % n,
        ' |   %s    |' % letter,
        ' |        |',
        ' ----------',
    ]

COL = 3          # 手牌每列宽：2 字符牌名 + 1 空格


def hand_block(hand: list[int], width: int, void: int | None = None) -> list[str]:
    """紧凑手牌：牌序一行、牌面一行，列宽固定 3，超宽自动分块。"""
    if not hand:
        return ['（无手牌）']
    per_row = max(1, (width + 1) // COL)
    out = []
    for start in range(0, len(hand), per_row):
        chunk = hand[start:start + per_row]
        idx = ''.join(str(start + i + 1).rjust(COL - 1).ljust(COL) for i in range(len(chunk)))
        tiles = ''.join(pad(tile_colored(t, dim=(void is not None and t // 9 == void)), COL)
                        for t in chunk)
        out.append(idx.rstrip())
        out.append(tiles.rstrip())
    return out


def _seat_text(seat, names=None) -> str:
    if names and seat < len(names):
        return names[seat][:2]
    return '东南西北'[seat % 4]


def _entry_text(entry, names=None) -> str:
    """一条巡行条目 -> `东4W` / `南4T[碰→东]`。兼容 2/3/4 元组。"""
    seat, tile = entry[0], entry[1]
    mark = entry[2] if len(entry) >= 3 else ''
    by = entry[3] if len(entry) >= 4 else None
    text = f'{_seat_text(seat, names)}{tile_colored(tile)}'
    if not mark:
        return text
    if by is None:
        tag = f'[{mark}]'
    elif isinstance(by, (list, tuple)):
        tag = f"[{mark}→{'/'.join(_seat_text(x, names) for x in by)}]"
    else:
        tag = f'[{mark}→{_seat_text(by, names)}]'
    return text + color.paint(tag, 'byellow')


def river_round_lines(rows: list, width: int, max_rows: int = 3,
                      names: list[str] | None = None) -> list[str]:
    """按巡一行：`第1巡 : 东5T 南6G[碰] 西7T 北9W`，超宽自动截断加 …。"""
    if not rows:
        return ['（无）']
    out = []
    shown = rows[-max_rows:] if len(rows) > max_rows else rows
    start = len(rows) - len(shown) + 1
    for i, row in enumerate(shown):
        parts = [_entry_text(e, names) for e in row]
        line = f'第{start + i}巡 : ' + ' '.join(parts)
        while dwidth(line) > width and parts:
            parts.pop()
            line = f'第{start + i}巡 : ' + ' '.join(parts) + ' …'
        out.append(line)
    if len(rows) > max_rows:
        out.insert(0, f'（前 {len(rows) - max_rows} 巡已折叠，按 V 展开）')
    return out


def river_lines(river: list[int], width: int, fold_after: int | None = None,
                colored: bool = False) -> list[str]:
    """牌河：3 列一张，按宽度自动换行；默认全量显示。"""
    cells = [(tile_colored(t) if colored else tile_txt(t)) for t in river]
    if fold_after is not None and len(river) > fold_after:
        cells = cells[:fold_after] + ['…']
    return wrap_items(cells, width, 3) or ['']

def rel_label(seat: int, me: int, n: int = 4) -> str:
    """相对座位的称呼：逆时针下家 / 对家 / 上家。"""
    if seat == me:
        return '你'
    d = (seat - me) % n
    return {1: '下家', 2: '对家', 3: '上家'}.get(d, f'{d}座')


def seat_line(p: dict) -> str:
    melds = ' '.join(f"{m['kind_cn']}: {tile_txt(m['tile'])}" for m in p.get('melds') or []) or '-'
    res = p.get('missing_residue')
    miss = f"缺{p['missing_cn']}" + (f" 残留 {res}" if res is not None else '')
    hand = f"手牌 {p['hand_count']} + 副露 {p['meld_count']} = {p['total']}"
    rel = p.get('rel')
    head = f"{p['seat_cn']}" + (f"/{rel}" if rel and rel != '你' else '')
    hosted = bool(p.get('hosted'))
    if p.get('won'):
        # 已胡 = 已离桌，托管随之结束；与「还在打的托管」分开表述
        wt = p.get('win_tile')
        if isinstance(wt, int):
            if p.get('selfdraw'):
                how = '自摸'
            elif p.get('win_from_cn'):
                how = f"{p['win_from_cn']}点炮"
            else:
                how = '点炮'
            flags = f"  已胡 {tile_txt(wt)} {how}"
        else:
            flags = '  已胡'
        if hosted:
            flags += ' · 托管已停'
        flags = color.paint(flags, 'grey')
    else:
        flags = color.paint('  托管中', 'yellow') if hosted else ''
    return f"{pad(head, 6)} {pad(p['nick'], 10)} {hand}   {miss}   副露 {melds}{flags}"

MIN_WIDTH = 46


def row(content: str, w: int) -> str:
    """固定宽的表格行：超宽先截断再补齐，保证边框不歪。"""
    return '| ' + pad(fit(content, w - 4), w - 4) + ' |'

def _faces(hand: list[int], width: int) -> list[str]:
    """一手牌按 3 列一张折行，返回若干行。"""
    if not hand:
        return ['']
    per = max(1, (width + 1) // COL)
    out = []
    for i in range(0, len(hand), per):
        chunk = hand[i:i + per]
        out.append(''.join(pad(tile_colored(t), COL) for t in chunk).rstrip())
    return out


def _col(text: str, width: int, align: str = 'left') -> str:
    """按显示宽度排版一个单元格（中英文混排也对齐）。"""
    text = fit(text, width)
    gap = max(0, width - dwidth(text))
    return (' ' * gap + text) if align == 'right' else (text + ' ' * gap)


def _tile_report(p: dict, win_of: dict, width: int) -> list[str]:
    """一家的牌整理成 `手牌：4T 5T   6T 7T 8T   1G 1G   碰: 4G   杠: 1T   已胡 6T 北家点炮`。"""
    from ..core.hu import decompose

    seat = p.get('seat', 0)
    melds = p.get('melds') or []
    w = win_of.get(seat)
    win_tile = w.get('tile') if w else None

    segs: list[str] = []
    hand_ids = p.get('hand') or []
    if hand_ids:
        if w:
            # 胡牌：按算番结构成搭
            counts = [0] * TILE_TYPES
            for t in hand_ids:
                if 0 <= t < TILE_TYPES:
                    counts[t] += 1
            void = p.get('missing')
            groups = decompose(counts, melds, -1 if void is None else void,
                               win_tile=win_tile)
            for i, g in enumerate(groups):
                segs.append(('手牌：' if i == 0 else '')
                            + ' '.join(tile_colored(t) for t in g))
        else:
            # 未胡：只按花色分段，不做假的成搭
            by_suit: dict[int, list[int]] = {}
            for t in sorted(hand_ids):
                by_suit.setdefault(t // 9, []).append(t)
            for i, (sfx, tiles) in enumerate(sorted(by_suit.items())):
                body = ' '.join(tile_colored(t) for t in tiles)
                segs.append(('手牌：' if i == 0 else '') + body)
    pungs = [m for m in melds if m.get('kind') == 'pung']
    kongs = [m for m in melds if m.get('kind') != 'pung']
    if pungs:
        segs.append('碰: ' + ' '.join(tile_colored(m['tile']) for m in pungs))
    if kongs:
        segs.append('杠: ' + ' '.join(tile_colored(m['tile']) for m in kongs))
    if w:
        how = '自摸' if w.get('selfdraw') else (
            f"{w.get('from_cn')}点炮" if w.get('from_cn') else '点炮')
        segs.append(f"已胡 {tile_colored(w['tile'])} {color.paint(how, 'byellow')}")
    if not segs:
        return ['（无牌）']

    # 段优先整体换行；只有单段本身超宽时才在段内按词折
    lines: list[str] = []
    cur = ''
    for seg in segs:
        cand = f'{cur}    {seg}' if cur else seg
        if dwidth(cand) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
            cur = ''
        if dwidth(seg) <= width:
            cur = seg
            continue
        words, line = seg.split(' '), ''
        for tok in words:
            cand = f'{line} {tok}' if line else tok
            if line and dwidth(cand) > width:
                lines.append(line)
                line = tok
            else:
                line = cand
        cur = line
    if cur:
        lines.append(cur)
    return lines


def settle_board(view: dict, delta: dict, wins: list[dict], width: int) -> list[str]:
    """结算明细板：按本局得失排序，逐家列出番型、手牌与副露。"""
    players = view.get('players') or []
    if not players:
        return []
    order = sorted(players, key=lambda p: (-delta.get(p.get('seat', 0), 0), p.get('seat', 0)))
    seat_cn = {p.get('seat'): p.get('seat_cn', '?') for p in players}
    win_of = {}
    for raw in wins or ():
        w = dict(raw)
        src = w.get('from')
        if src is not None and not w.get('selfdraw'):
            w['from_cn'] = f"{seat_cn.get(src, '?')}家"
        win_of.setdefault(w.get('seat'), w)

    # 窄屏时收窄列宽，保证「列 + 牌面」一定放得下
    rank_w, delta_w = 5, 6
    if width >= 100:
        name_w, desc_w = 16, 20
    elif width >= 70:
        name_w, desc_w = 12, 14
    else:
        name_w, desc_w = 9, 10
    indent = rank_w + name_w + delta_w + 2 + desc_w
    report_w = max(8, width - indent)

    lines = [(_col('名次', rank_w) + _col('玩家', name_w) + _col('本局', delta_w, 'right')
              + '  ' + _col('说明', desc_w) + '牌面').rstrip()]
    blank = ' ' * (rank_w + name_w + delta_w + 2 + desc_w)
    for rank, p in enumerate(order, 1):
        seat = p.get('seat', 0)
        w = win_of.get(seat)
        if w:
            how = '自摸' if w.get('selfdraw') else '点炮'
            desc = f"{' '.join(w.get('types') or [])} {w.get('capped', 0)}番 {how}"
        elif p.get('residue'):
            desc = f"花猪（残留 {p['residue']}）"
        elif p.get('no_call'):
            desc = '未胡·无叫'
        elif p.get('caller_fan') is not None:
            desc = f"未胡·听{int(p['caller_fan'])}番"
        else:
            desc = '未胡'
        first = (_col(str(rank), rank_w)
                 + _col(f"{p.get('seat_cn', '?')} {p.get('nick', '?')}", name_w)
                 + _col(f"{delta.get(seat, 0):+d}", delta_w, 'right')
                 + '  ' + _col(desc, desc_w))
        lines.append(first.rstrip())
        for tl in _tile_report(p, win_of, report_w):
            lines.append((blank + tl).rstrip())
    return lines


def render(view: dict, width: int = 120, big: bool = True, settle_summary: str = '',
           settle_lines: list[str] = None, note: str = '',
           board: list[str] = None) -> list[str]:
    w = max(MIN_WIDTH, int(width))     # 太窄时按 46 列排版，宁可截断也不让边框错位
    out = []
    tail = '轮到你' if view.get('your_turn') else '等待'
    tail = color.paint(tail, 'bgreen') if view.get('your_turn') else color.paint(tail, 'grey')
    left = str(view['wall_left'])
    left = color.paint(left, 'bred') if isinstance(view['wall_left'], int) and view['wall_left'] <= 10 else left
    dealer = view.get('dealer_name')
    head = f"房间 {view['room']} · 第 {view['round']} 局 · 剩 {left} 张"
    if dealer:
        head += f" · 庄 {dealer}"
    head += f" · {tail}"
    head = fit(head, w - 8)
    out.append('+-- ' + head + ' ' + '-' * max(0, w - 6 - dwidth(head)) + '+')
    for p in view['players']:
        out.append('| ' + pad(fit(seat_line(p), w - 4), w - 4) + ' |')
    out.append('|' + '-' * (w - 2) + '|')
    out.append(row('牌河（按打出顺序；已被碰/杠/胡的牌不在此列）', w))
    for line in river_lines(view['river'], w - 6, colored=True) or ['']:
        out.append(row(line, w))
    cur = view.get('cur_row') or []
    if cur:
        names = [p['seat_cn'] for p in view.get('players', [])]
        label = f"第{view.get('cur_round', 1)}巡"
        parts = [_entry_text(e, names) for e in cur[0]]
        line = label + ' : ' + ' '.join(parts)
        while dwidth(line) > w - 6 and parts:
            parts.pop()
            line = label + ' : ' + ' '.join(parts) + ' …'
        out.append(row(line, w))
    out.append('|' + '-' * (w - 2) + '|')
    me = view['me']
    out.append(row(seat_line(me), w))
    hand = me['hand']
    if big:
        for i in range(0, len(hand), 7):
            chunk = hand[i:i + 7]
            nums = [str(i + j + 1).center(11) for j in range(len(chunk))]
            out.append(row(''.join(nums), w))
            arts = [tile_art(t) for t in chunk]
            for r in range(6):
                out.append(row(''.join(a[r] for a in arts), w))
    else:
        void = me.get('missing')
        for line in hand_block(hand, w - 6, void):
            out.append(row(line, w))
    out.append(row('> _', w))
    hint = view.get('hint', '')
    if note:
        hint = f'{hint}    {note}' if hint else note
    out.append(row('提示: ' + color.paint(hint, 'bcyan'), w))
    out.append('+' + '-' * (w - 2) + '+')
    if settle_summary:
        out.append(row(settle_summary, w))
        for l in (board or []):
            out.append(row(l, w))
        for l in (settle_lines or []):
            out.append(row(l, w))
        out.append('+' + '-' * (w - 2) + '+')
    return out
