"""结算内核：胡牌分、杠分、花猪、查叫、退杠、诈胡/相公。

口径固定为《川麻规则 v7》§1.2 §1.5 §1.6 §3.1-§3.8：

- 胡牌分 = ``2 ** min(番, cap_fan) + (自摸 ? selfdraw_bonus : 0)``。
- 只有番数封顶，附加分（自摸加分、杠分、花猪、查叫、诈胡、相公）不封顶。
- 杠分即时记账：暗杠 2/家、贴杠 1/家、打杠 2/点杠者；已胡者不付后续杠分。
- 不听者原路退杠分；杠上炮只转移该杠收入，一炮多响由胡牌者平分。
- 流局先赔花猪（8 分/非花猪，含已胡者），花猪不参与查叫；查叫按理论最大番封顶赔付。
- 全部函数纯计算，返回的分差字典求和恒为 0。

``kong_log`` 记录形状（按发生顺序）::

    {'kind': 'kong_an' | 'kong_add' | 'kong_direct',
     'actor': seat,
     'payers': {seat: 分},      # 可省略，按 kind/rules 现算
     'transfer': True,          # 该杠是杠上炮，收入转给胡牌者
     'delta': {seat: 分}}       # 也可直接给已记账分差

``winners`` 元素形状::

    {'seat': seat, 'fan': 番, 'selfdraw': bool, 'payers': [seat]}

或三元组 ``(seat, fan, selfdraw)``；三元组与缺省 payers 时用 ``settle(payers=...)``。
"""
from __future__ import annotations

from .errors import Err
from .rules import DEFAULT_RULES, Rules

_ZERO = 0

_KONG_ALIASES = {
    'kong_an': 'kong_an',
    'an': 'kong_an',
    'kong_add': 'kong_add',
    'add': 'kong_add',
    'kong_direct': 'kong_direct',
    'direct': 'kong_direct',
}


def _r(rules, name: str, default: int) -> int:
    """兼容 Rules 对象与 dict 规则表。"""
    if isinstance(rules, dict):
        value = rules.get(name, default)
    else:
        value = getattr(rules, name, default)
    return int(value)


def _clean(delta: dict[int, int]) -> dict[int, int]:
    """去掉 0 分条目，保持插入顺序。"""
    return {seat: points for seat, points in delta.items() if points}


def _add(delta: dict[int, int], seat: int, points: int) -> None:
    if points:
        delta[seat] = delta.get(seat, _ZERO) + points


def _merge(target: dict[int, int], part: dict[int, int]) -> None:
    for seat, points in part.items():
        _add(target, seat, points)


def _seats(items) -> list[int]:
    """把座位列表/含 seat 的字典列表/座位集合归一化为去重列表。"""
    if items is None:
        return []
    if isinstance(items, dict):
        items = [items] if 'seat' in items else list(items.keys())
    out: list[int] = []
    for item in items:
        seat = item.get('seat') if isinstance(item, dict) else item
        if isinstance(seat, int) and seat not in out:
            out.append(seat)
    return out


# --------------------------------------------------------------------------- #
# 单项结算
# --------------------------------------------------------------------------- #

def pay_win(winner: int, capped: int, selfdraw: bool, payers: list[int], rules=DEFAULT_RULES) -> dict[int, int]:
    """一名玩家胡牌的收付。

    自摸时每个未胡 payer 各付一份；点炮时每个 payer（炮者）各付一份。
    自摸加 1 分是附加分，不乘倍数、不受番封顶影响；番数封顶后再算分。
    """
    winner = int(winner)
    fan = max(0, int(capped))
    base = 2 ** min(fan, _r(rules, 'cap_fan', 3))
    amount = base + (_r(rules, 'selfdraw_bonus', 1) if selfdraw else 0)

    targets = [seat for seat in _seats(payers) if seat != winner]
    delta: dict[int, int] = {}
    _add(delta, winner, amount * len(targets))
    for seat in targets:
        _add(delta, seat, -amount)
    return _clean(delta)


def pay_kong(kind: str, actor: int, alive: list[int], rules=DEFAULT_RULES) -> dict[int, int]:
    """一次杠的即时收付。

    ``alive`` 是开杠时未胡在场者；暗杠/贴杠每人付一档，打杠只由点杠者付。
    打杠时 ``alive`` 传 ``[点杠者]``（若误传全场，取第一个非 actor 座位）。
    """
    key = _KONG_ALIASES.get(str(kind))
    if key is None:
        raise Err('E_KONG_KIND', f'未知杠型: {kind}')
    actor = int(actor)

    seats = [seat for seat in _seats(alive) if seat != actor]
    if key == 'kong_direct':
        if not seats:
            return {}
        seats = seats[:1]
        unit = _r(rules, 'kong_direct', 2)
    elif key == 'kong_an':
        unit = _r(rules, 'kong_an', 2)
    else:
        unit = _r(rules, 'kong_add', 1)

    delta: dict[int, int] = {}
    _add(delta, actor, unit * len(seats))
    for seat in seats:
        _add(delta, seat, -unit)
    return _clean(delta)


def settle_pig(pig: int, alive: list[int], rules=DEFAULT_RULES,
               pigs=()) -> dict[int, int]:
    """花猪赔付：赔给每个**非花猪**在场玩家（含已胡者），每名固定 ``pig_points``。

    v7 §1.2：花猪之间不互赔，所以 ``pigs`` 里的其他人不算收款方。
    """
    pig = int(pig)
    points = _r(rules, 'pig_points', 8)
    others = {int(x) for x in pigs} - {pig}
    targets = [seat for seat in _seats(alive) if seat != pig and seat not in others]
    if not targets:
        return {}
    delta: dict[int, int] = {pig: -points * len(targets)}
    for seat in targets:
        _add(delta, seat, points)
    return _clean(delta)


def settle_check_call(callers: dict[int, int], no_call: list[int], rules=DEFAULT_RULES) -> dict[int, int]:
    """流局查叫：每个无叫者按每个听牌者的理论最大番赔付，番数封顶。"""
    cap = _r(rules, 'cap_fan', 3)
    fans = {int(seat): max(0, int(fan)) for seat, fan in dict(callers or {}).items()}
    payers = [seat for seat in _seats(no_call) if seat not in fans]

    delta: dict[int, int] = {}
    for payer in payers:
        for caller, fan in fans.items():
            amount = 2 ** min(fan, cap)
            _add(delta, payer, -amount)
            _add(delta, caller, amount)
    return _clean(delta)


def refund_kong(kong_log: list[dict], players, rules=DEFAULT_RULES) -> dict[int, int]:
    """给指定玩家（花猪 / **无叫者**）原路退自己开杠的收入；已转移的杠上炮不退。

    v0.6.1 口径：流局退杠分的条件是「**没胡牌且没上听**」，不是「没胡牌」。听牌但没胡
    （荒庄）的玩家保留杠分；因此 `who` 只应传无叫者与花猪，不能传所有未胡者。
    """
    who = set(_seats(players))
    delta: dict[int, int] = {}
    for record in kong_log or ():
        if record.get('transfer') or record.get('actor') not in who:
            continue
        payers = record.get('payers') or {}
        if isinstance(payers, dict):
            pairs = [(int(seat), int(points)) for seat, points in payers.items()]
        else:
            unit = _kong_unit(record.get('kind'), rules)
            pairs = [(seat, unit) for seat in _seats(payers)]
        total = sum(points for _, points in pairs)
        if not total:
            continue
        _add(delta, int(record['actor']), -total)
        for seat, points in pairs:
            _add(delta, seat, points)
    return _clean(delta)


def _explicit_transfer_seats(record: dict) -> list[int]:
    """杠上炮记录里显式标注的收款胡家（``to`` 优先，兼容 ``winners``/``transfer_to``）。"""
    for key in ('to', 'winners', 'transfer_to'):
        value = record.get(key)
        if value is None or value == [] or value == ():
            continue
        if isinstance(value, int) and not isinstance(value, bool):
            value = [value]
        seats = _seats(value)
        if seats:
            return seats
    return []


def _transfer_targets(record: dict, default_seats, fallback) -> list[int]:
    """该杠收入应转给谁：有显式标注只认标注；老记录才回落到整局胡牌名单。"""
    seats = _explicit_transfer_seats(record)
    if seats:
        return seats
    seats = _seats(default_seats) or [int(fallback)]
    if int(fallback) not in seats:
        seats.append(int(fallback))
    return seats


def transfer_kong(kong_log: list[dict], winner: int, ron_seats: list[int], rules=DEFAULT_RULES) -> dict[int, int]:
    """杠上炮：把被转移的杠收入从开杠者转给胡牌者，多人平分且不丢失余数。

    只处理 ``transfer`` 为真的记录；记录都没标记时视为已由调用方筛好，全部转移。
    单条记录带 ``to``（这张弃牌的胡牌者）时按它分，不再按整局胡牌名单分。
    """
    records = [record for record in (kong_log or ()) if record.get('transfer')] or list(kong_log or ())
    if not records:
        return {}

    winner = int(winner)

    delta: dict[int, int] = {}
    for record in records:
        seats = _transfer_targets(record, ron_seats, winner)
        payers = record.get('payers') or {}
        if isinstance(payers, dict):
            total = sum(int(points) for points in payers.values())
        else:
            total = _kong_unit(record.get('kind'), rules) * len(_seats(payers))
        if not total:
            continue
        actor = int(record['actor'])
        _add(delta, actor, -total)
        share, extra = divmod(total, len(seats))
        for index, seat in enumerate(seats):
            _add(delta, seat, share + (1 if index < extra else 0))
    return _clean(delta)


def _kong_unit(kind, rules) -> int:
    key = _KONG_ALIASES.get(str(kind))
    if key is None:
        raise Err('E_KONG_KIND', f'未知杠型: {kind}')
    return _r(rules, {'kong_an': 'kong_an', 'kong_add': 'kong_add', 'kong_direct': 'kong_direct'}[key],
              {'kong_an': 2, 'kong_add': 1, 'kong_direct': 2}[key])


# --------------------------------------------------------------------------- #
# 汇总
# --------------------------------------------------------------------------- #

def settle(*, winners=(), payers=(), players=None, alive=None, kong_log=(), pig=None,
           callers=None, no_call=(), false_win=(), wrong_count=(), rules=DEFAULT_RULES) -> dict[int, int]:
    """整局汇总结算，返回值求和为 0。

    结算顺序：杠分入账 → 杠上炮转移 → 按胡牌顺序收胡牌分 → 花猪赔付并退杠分
    → 无叫者查叫赔付并退杠分 → 诈胡/相公赔付在场未胡者。

    杠分记录最好带上发生时点的 ``payers``/``alive``：若不带的杠发生在某家胡牌之前，
    ``settle`` 只能按最终未胡名单估算，可能漏收已胡者当时应付的那一份。

    - ``winners`` 按胡牌顺序；自摸只向此刻未胡在场者收，已胡者不再付后续杠分。
    - ``payers`` 是点炮者，供未在 winner 内单独指明 payers 的点炮胡使用。
    - ``callers`` 是 ``{听牌者: 理论最大番}``；``pig`` 自动不参与查叫。
    - ``false_win`` / ``wrong_count`` 元素为座位或
      ``{'seat': seat, 'fans': {收款者: 番}}``；未给 fan 时按封顶番赔付。
    """
    return _settle_core(
        winners=winners, payers=payers, players=players, alive=alive, kong_log=kong_log,
        pig=pig, callers=callers, no_call=no_call, false_win=false_win,
        wrong_count=wrong_count, rules=rules, collect=False)


def settle_detail(*, winners=(), payers=(), players=None, alive=None, kong_log=(), pig=None,
                  callers=None, no_call=(), false_win=(), wrong_count=(), rules=DEFAULT_RULES):
    """与 :func:`settle` 同一套规则，另给出逐笔得分明细（分 - 原因 - 谁给谁）。

    返回 ``{'delta': {seat: 分}, 'items': [...]}``；item 形如
    ``{'from': 付款方, 'to': 收款方, 'points': 正分, 'kind': 项目, 'reason': 说明}``。
    明细由同一实现产生，按座位汇总后与 ``delta`` 完全一致。
    """
    delta, items = _settle_core(
        winners=winners, payers=payers, players=players, alive=alive, kong_log=kong_log,
        pig=pig, callers=callers, no_call=no_call, false_win=false_win,
        wrong_count=wrong_count, rules=rules, collect=True)
    return {'delta': delta, 'items': items}


_KONG_NAMES = {'kong_an': '暗杠', 'kong_add': '贴杠', 'kong_direct': '点杠'}


def _settle_core(*, winners=(), payers=(), players=None, alive=None, kong_log=(), pig=None,
                 callers=None, no_call=(), false_win=(), wrong_count=(), rules=DEFAULT_RULES,
                 collect=False):
    cap = _r(rules, 'cap_fan', 3)
    # pig 允许传一个座位，也允许多个（多家花猪）
    if pig is None:
        pig_seats: list[int] = []
    elif isinstance(pig, (list, tuple, set)):
        pig_seats = [int(s) for s in pig]
    else:
        pig_seats = [int(pig)]
    pig_seat = pig_seats[0] if pig_seats else None
    faults = _faults(false_win or ()) + _faults(wrong_count or ())

    normalized_winners: list[dict] = []
    for entry in winners or ():
        if isinstance(entry, dict):
            seat = entry.get('seat')
            fan = entry.get('fan', entry.get('capped', 0))
            selfdraw = bool(entry.get('selfdraw', False))
            own_payers = entry.get('payers')
            types = list(entry.get('types') or [])
        else:
            seat, fan = entry[0], entry[1]
            selfdraw = bool(entry[2]) if len(entry) > 2 else False
            own_payers = None
            types = []
        normalized_winners.append({'seat': int(seat), 'fan': int(fan),
                                    'selfdraw': selfdraw,
                                    'payers': _seats(own_payers) if own_payers is not None else None,
                                    'types': types})

    won_seats = [entry['seat'] for entry in normalized_winners]
    known = set(_seats(players))
    known.update(won_seats)
    known.update(_seats(payers))
    known.update(_seats(alive))
    known.update(seat for record in kong_log or () for seat in _record_seats(record))
    for ps in pig_seats:
        known.add(ps)
    known.update(seat for seat, _ in faults)
    players_all = sorted(known | set(_seats(players)))

    alive_seats = [seat for seat in players_all if seat not in won_seats] if alive is None else _seats(alive)
    alive_seats = [seat for seat in alive_seats if seat not in won_seats]

    delta: dict[int, int] = {}
    items: list[dict] = []

    def _rec(src, dst, pts, kind, reason):
        if collect and pts:
            items.append({'from': int(src), 'to': int(dst), 'points': int(pts),
                          'kind': kind, 'reason': reason})

    records: list[dict] = []
    for raw in kong_log or ():
        record = _normalize_kong(raw, alive_seats, rules)
        records.append(record)
        _merge(delta, _record_delta(record))
        actor = record['actor']
        for seat, points in record['payers'].items():
            _rec(seat, actor, points, 'kong', _KONG_NAMES.get(record['kind'], '杠分'))

    transferred = [record for record in records if record['transfer']]
    if transferred:
        tw = normalized_winners[0]['seat'] if normalized_winners else (
            pig_seat if pig_seat is not None else 0)
        _merge(delta, transfer_kong(transferred, tw, won_seats, rules))
        if collect:
            for record in transferred:
                total = sum(int(points) for points in record['payers'].values())
                if not total:
                    continue
                actor = int(record['actor'])
                seats = _transfer_targets(record, won_seats, tw)
                share, extra = divmod(total, len(seats))
                for index, seat in enumerate(seats):
                    _rec(actor, seat, share + (1 if index < extra else 0),
                         'kong_transfer', '杠上炮 · 转给胡家')

    already_won: list[int] = []
    for entry in normalized_winners:
        seat = entry['seat']
        if entry['selfdraw']:
            # 自摸按“此刻未胡”收：后胡者先前仍要付，已胡者不再付
            targets = [player for player in players_all
                       if player not in already_won and player != seat]
        else:
            targets = entry['payers'] if entry['payers'] is not None else _seats(payers)
            targets = [player for player in targets if player != seat]
        _merge(delta, pay_win(seat, entry['fan'], entry['selfdraw'], targets, rules))
        if collect:
            fan_c = min(max(0, int(entry['fan'])), cap)
            amount = 2 ** fan_c + (_r(rules, 'selfdraw_bonus', 1) if entry['selfdraw'] else 0)
            types = entry.get('types') or []
            head = '自摸' if entry['selfdraw'] else '点炮'
            reason = head + (' · ' + ' '.join(types) if types else '') + f' {fan_c}番'
            for target in targets:
                _rec(target, seat, amount, 'win', reason)
        if seat not in already_won:
            already_won.append(seat)

    for ps in pig_seats:
        _merge(delta, settle_pig(ps, players_all, rules, pigs=pig_seats))
        if collect:
            pts = _r(rules, 'pig_points', 8)
            others = set(pig_seats) - {ps}
            for target in players_all:
                if target != ps and target not in others:
                    _rec(ps, target, pts, 'pig', '花猪赔付')
        _merge(delta, refund_kong(records, [ps], rules))
        if collect:
            for record in records:
                if record.get('transfer') or record.get('actor') != ps:
                    continue
                for seat, pts in record['payers'].items():
                    _rec(ps, seat, pts, 'kong_refund', '花猪 · 退杠分')

    if rules is not None and _r(rules, 'check_call', 1):
        listeners = {seat: fan for seat, fan in dict(callers or {}).items()
                     if seat not in already_won and seat not in pig_seats}
        silent = [seat for seat in _seats(no_call or ())
                  if seat not in already_won and seat not in pig_seats]
        # 查叫赔付：没人听牌时自然为 0；退杠分**只**看有没有无叫者，
        # 不能跟着 callers 一起跳过，否则「全场都没听」时谁都不退杠（v0.6.1）。
        if listeners:
            _merge(delta, settle_check_call(listeners, silent, rules))
            if collect:
                for payer in silent:
                    for caller, fan in listeners.items():
                        amount = 2 ** min(max(0, int(fan)), cap)
                        _rec(payer, caller, amount, 'call', f'查叫 · 听{int(fan)}番')
        if silent:
            _merge(delta, refund_kong(records, silent, rules))
            if collect:
                for record in records:
                    if record.get('transfer') or record.get('actor') not in silent:
                        continue
                    actor = int(record['actor'])
                    for seat, pts in record['payers'].items():
                        _rec(actor, seat, pts, 'kong_refund', '未听 · 退杠分')

    for faulty, fans in faults:
        targets = [seat for seat in alive_seats if seat != faulty]
        for target in targets:
            fan = max(0, int(fans.get(target, fans.get(-1, cap))))
            amt = 2 ** min(fan, cap)
            _add(delta, faulty, -amt)
            _add(delta, target, amt)
            _rec(faulty, target, amt, 'fault', '犯规赔付')

    delta = _clean(delta)
    if collect:
        return delta, items
    return delta


def _record_seats(record: dict) -> list[int]:
    if not isinstance(record, dict):
        return []
    out = [int(record['actor'])] if 'actor' in record else []
    for key in ('alive', 'payers', 'delta'):
        value = record.get(key)
        if isinstance(value, dict):
            out.extend(int(seat) for seat in value)
        else:
            out.extend(_seats(value))
    return out


def _normalize_kong(raw: dict, alive: list[int], rules) -> dict:
    if 'delta' in raw:
        delta = {int(seat): int(points) for seat, points in dict(raw['delta']).items()}
        actor = raw.get('actor')
        if actor is None:
            positives = [seat for seat, points in delta.items() if points > 0]
            if len(positives) != 1:
                raise Err('E_KONG_ACTOR', 'delta 记录缺少唯一 actor')
            actor = positives[0]
        payers = raw.get('payers')
        if isinstance(payers, dict):
            pairs = {int(seat): int(points) for seat, points in payers.items()}
        else:
            pairs = {seat: -points for seat, points in delta.items() if seat != actor and points < 0}
        out = {'kind': raw.get('kind'), 'actor': int(actor),
               'payers': pairs, 'transfer': bool(raw.get('transfer'))}
        to = _explicit_transfer_seats(raw)
        if to:
            out['to'] = to
        return out

    kind = raw.get('kind')
    actor = int(raw['actor'])
    payers = raw.get('payers')
    if payers is None:
        delta = pay_kong(kind, actor, raw.get('alive', alive), rules)
        out = {'kind': kind, 'actor': actor,
               'payers': {seat: -points for seat, points in delta.items() if seat != actor},
               'transfer': bool(raw.get('transfer'))}
        to = _explicit_transfer_seats(raw)
        if to:
            out['to'] = to
        return out
    if isinstance(payers, dict):
        pairs = {int(seat): int(points) for seat, points in payers.items()}
    else:
        unit = _kong_unit(kind, rules)
        pairs = {seat: unit for seat in _seats(payers) if seat != actor}
    out = {'kind': kind, 'actor': actor, 'payers': pairs,
           'transfer': bool(raw.get('transfer'))}
    to = _explicit_transfer_seats(raw)
    if to:
        out['to'] = to
    return out


def _record_delta(record: dict) -> dict[int, int]:
    delta: dict[int, int] = {}
    total = sum(record['payers'].values())
    if total:
        _add(delta, record['actor'], total)
        for seat, points in record['payers'].items():
            _add(delta, seat, -points)
    return delta


def _faults(items) -> list[tuple[int, dict[int, int]]]:
    if isinstance(items, dict):
        items = [items] if 'seat' in items else [
            {'seat': seat, 'fans': fans} for seat, fans in items.items()]
    out: list[tuple[int, dict[int, int]]] = []
    for item in items:
        if isinstance(item, dict):
            seat = int(item['seat'])
            raw_fans = item.get('fans')
            if isinstance(raw_fans, dict):
                fans = {int(who): int(fan) for who, fan in raw_fans.items()}
            else:
                fans = {-1: int(raw_fans)} if raw_fans is not None else {}
        else:
            seat, fans = int(item), {}
        out.append((seat, fans))
    return out


def validate_zero_sum(delta: dict[int, int]) -> bool:
    """分差字典守恒校验：空表或总和为 0 才算通过。"""
    if not isinstance(delta, dict):
        return False
    try:
        return sum(int(points) for points in delta.values()) == 0
    except (TypeError, ValueError):
        return False
