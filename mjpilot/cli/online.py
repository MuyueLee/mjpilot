"""联网客户端：登录 → 大厅 → 房间 → 对局 → 结算 → 再来一局。"""
import asyncio
from ..net.client import Client
from .render import render, rel_label, settle_board
from .input import parse, parse_exchange, prompt
from .screen_reader import speak_view, speak_prompt, speak_settle
from ..core.errors import Err

MELD_CN = {'pung': '碰', 'kong_direct': '杠', 'kong_add': '杠', 'kong_an': '暗杠'}
SUIT_CN = '条筒万'
SEATS = '东南西北'


def _from_cn_snap(g: dict, p: dict, me: int) -> str | None:
    src = p.get('win_from')
    if src is None:
        return None
    return '你' if src == me else f'{SEATS[src % 4]}家'


def view_from_snap(snap: dict) -> dict:
    """服务端 snap -> 渲染器 view。"""
    g = snap.get('game') or {}
    seat = snap.get('seat', snap.get('you', 0))
    players = []
    for p in g.get('players', []):
        players.append({
            'seat': p['seat'],
            'seat_cn': SEATS[p['seat']],
            'rel': rel_label(p['seat'], seat, len(g.get('players') or [0, 0, 0, 0])),
            'nick': p.get('nick', f"P{p['seat']}"),
            'hand_count': p['hand_count'],
            'meld_count': p['meld_count'],
            'total': p['hand_count'] + p['meld_count'],
            'missing_cn': SUIT_CN[p['missing']] if p.get('missing') is not None else '未定',
            'missing_residue': (g.get('me', {}).get('residue') if p['seat'] == seat else None),
            'melds': [{'kind': m.get('kind'),
                       'kind_cn': MELD_CN.get(m.get('kind'), m.get('kind', '')),
                       'tile': m['tile']} for m in p.get('melds') or []],
            'hosted': p.get('hosted', False),
            'won': p.get('won', False), 'win_tile': p.get('win_tile'),
            'win_from_cn': _from_cn_snap(g, p, seat), 'selfdraw': p.get('won') and p.get('win_from') is None,
        })
    me = players[seat] if players else {
        'seat_cn': '?', 'nick': '?', 'hand_count': 0, 'meld_count': 0,
        'total': 0, 'missing_cn': '未定', 'missing_residue': None, 'melds': []}
    m = g.get('me', {})
    me['hand'] = [t for t, c in enumerate(m.get('hand', [])) for _ in range(c)]
    me['melds'] = [{'kind_cn': MELD_CN.get(x['kind'], x['kind']), 'tile': x['tile']}
                   for x in (m.get('melds') or me.get('melds') or [])]
    return {
        'room': snap.get('room', '?'), 'round': g.get('round', 1),
        'wall_left': g.get('wall_left', 0),
        'your_turn': (g.get('turn') == seat and (g.get('actions') or [])),
        'players': players, 'river': g.get('river', []),
        'river_rows': g.get('river_rows'), 'cur_row': g.get('cur_row'),
        'cur_round': g.get('cur_round', 1), 'me': me,
        'hint': prompt(g.get('actions', []), m.get('hand_count', 0)),
        'phase': g.get('phase'),
        'window_left': g.get('window_left'),
    }


async def _line(text: str) -> str:
    return await asyncio.get_running_loop().run_in_executor(None, input, text)


async def _ask(options, hand_len, screen_reader=False):
    while True:
        try:
            raw = await _line('输入: ' if screen_reader else '> ')
        except EOFError:
            raise Err('E_EOF', '输入结束')
        try:
            return parse(raw, hand_len, options)
        except Err as e:
            print(f'! {e.msg}')


def _announce(ev: dict, sr: bool) -> None:
    """把事件播报出来：屏读逐条一句，普通模式一行。"""
    e = ev.get('e')
    seat = ev.get('seat')
    who = SEATS[seat] if isinstance(seat, int) and 0 <= seat < 4 else '?'
    text = None
    if e == 'discard':
        text = f"{who} 打 {ev.get('tile')}"
    elif e in ('claim', 'kong'):
        text = f"{who} {MELD_CN.get(ev.get('kind'), e)} {ev.get('tile')}"
    elif e == 'win':
        text = f"{who} 胡了 {' '.join(ev.get('types') or [])} {ev.get('capped')} 番"
    elif e == 'trust':
        text = f"{who} {'进入托管' if ev.get('on') else '取消托管'}"
    elif e == 'claim_req':
        opts = [MELD_CN.get(o, o) for o in (ev.get('options') or []) if o != 'pass']
        text = f"{who} 可 {'/'.join(opts)} {ev.get('tile')}" if opts else None
    elif e == 'ready':
        text = f"{who} 已准备"
    elif e == 'miss_set':
        text = f"{who} 定缺 {SUIT_CN[ev.get('suit', 0)]}"
    if not text:
        return
    print(('[播报] ' if sr else '  ') + text)


async def run_online(args, rules=None):
    from ..core.rules import DEFAULT_RULES
    from .. import app_auth
    from ..net.security import client_ssl_context
    rules = rules or DEFAULT_RULES
    sr = getattr(args, 'screen_reader', False)
    if getattr(args, 'plain', False):
        client = Client()
    else:
        secret = app_auth.APP_AUTH_SECRET
        secret_path = getattr(args, 'app_secret_file', None)
        if secret_path:
            try:
                with open(secret_path, 'r', encoding='utf-8') as f:
                    secret = f.read().strip()
            except OSError as exc:
                raise SystemExit(f'[错误] 打不开认证密钥文件 {secret_path}: {exc}')
        ca_file = getattr(args, 'ca_file', None)
        ctx = (client_ssl_context(cafile=ca_file) if ca_file
               else app_auth.app_ssl_context())
        client = Client(ssl_context=ctx, auth_secret=secret)
    await client.connect(args.host, args.port, args.nick or '玩家')
    print(f'已连接 {args.host}:{args.port}'
          f'{"（明文）" if getattr(args, "plain", False) else "（TLS + APP认证）"}')

    st = {'snap': None, 'settle': None, 'log': []}

    def on_frame(kind, payload):
        if kind == 'snap':
            st['snap'] = payload
        elif kind == 'evt':
            e = payload.get('e')
            if e == 'settle':
                st['settle'] = payload
            else:
                st['log'].append(payload)
                _announce(payload, sr)

    client.on_frame(on_frame)
    if client.snapshot:
        st['snap'] = client.snapshot

    # ---- 大厅 ----
    while st['snap'] is None or (st['snap'].get('status') != 'playing'):
        if st['settle'] is not None:
            break
        cmd = (await _line('[C]建房 [J]加入 [R]准备 [S]开局 [Q]退出 > ')).strip().lower()
        if cmd == 'q':
            await client.close()
            return 0
        try:
            if cmd == 'c':
                print('房号', await client.create(
                    exchange_three=bool(getattr(rules, 'exchange_three', False)),
                    allow_pinghu=bool(getattr(rules, 'allow_pinghu', False))))
            elif cmd == 'j':
                await client.join((await _line('房号: ')).strip().upper())
                print('已加入')
            elif cmd == 'r':
                await client.send('ready')
                print('已准备')
            elif cmd == 's':
                await client.send('start')
        except Err as e:
            print(f'! {e.msg}')
        await asyncio.sleep(0.15)

    # ---- 对局 ----
    names = {}
    while True:
        snap = st['snap']
        if snap:
            for p in (snap.get('game') or {}).get('players', []):
                names[p['seat']] = p.get('nick', f"P{p['seat']}")
        if st['settle'] is not None:
            break
        g = (snap or {}).get('game') or {}
        seat = (snap or {}).get('seat', 0)
        actions = g.get('actions') or []
        if not actions:
            await asyncio.sleep(0.05)
            continue
        v = view_from_snap(snap)
        left = v.get('window_left')
        if sr:
            for line in speak_view(v):
                print(line)
            print(speak_prompt(v['hint']))
            if left is not None:
                print(f'[播报] 倒计时 {left} 秒，超时按过处理。')
        else:
            print('\n'.join(render(v, args.width,
                                   note=(f'倒计时 {left}s' if left is not None else ''))))
        if g.get('phase') == 'exchange':
            hand_ids = sorted(v['me']['hand'])
            while True:
                raw = await _line('换三张（输入3个同花色位置，如 1 2 3）> ')
                try:
                    act = parse_exchange(raw, hand_ids)
                except Err as e:
                    print(f'! {e.msg}')
                    continue
                try:
                    await client.send('exchange', tiles=act['tiles'])
                except Err as e:
                    print(f'! {e.msg}')
                st['snap'] = None
                break
            continue
        act = await _ask(actions, v['me']['hand_count'], sr)
        if act.get('kind') == '__ui':
            break
        payload = {k: val for k, val in act.items() if k != 'kind'}
        try:
            await client.send(act['kind'], **payload)
        except Err as e:
            print(f'! {e.msg}')
        st['snap'] = None

    # ---- 结算 ----
    settle = st['settle'] or {}
    delta = settle.get('delta') or {}
    summary = '本局: ' + '  '.join(
        f"{names.get(int(k), k)} {val:+d}" for k, val in sorted(delta.items(), key=lambda kv: int(kv[0])))
    detail = [f"胡 {names.get(w.get('seat'), '?')} {' '.join(w.get('types') or [])} {w.get('capped')} 番"
              for w in settle.get('wins') or []]
    if sr:
        print(speak_settle({int(k): val for k, val in delta.items()}, {}))
    snap = st['snap']
    detailed = False
    while True:
        v = view_from_snap(snap) if snap else None
        if v and not sr:
            pigs = {int(x) for x in (settle.get('pigs') or [])}
            callers = {int(k): val for k, val in (settle.get('callers') or {}).items()}
            no_call = {int(x) for x in (settle.get('no_call') or [])}
            for pl in v['players']:
                seat = pl.get('seat')
                if seat in pigs:
                    pl['pig'] = True
                if seat in callers:
                    pl['caller_fan'] = callers[seat]
                if seat in no_call:
                    pl['no_call'] = True
        if v:
            board = settle_board(v, {int(k): val for k, val in delta.items()},
                                 settle.get('wins') or [],
                                 max(46, args.width) - 6)
            print('\n'.join(render(v, args.width,
                                   settle_summary=summary, board=board,
                                   settle_lines=detail if detailed else None)))
        else:
            print(summary)
            if detailed:
                for line in detail or ['（无）']:
                    print(' ', line)
        print(f"  [{'明细' if detailed else '简要'}]  D 切换   A 再来一局   Q 退出")
        cmd = (await _line('> ')).strip().lower()
        if cmd == 'd':
            detailed = not detailed
            continue
        break
    if cmd == 'a':
        try:
            await client.send('again')
            print('已请求再来一局')
        except Err as e:
            print(f'! {e.msg}')
    await client.close()
    return 0
