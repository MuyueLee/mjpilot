"""单机模式：本地开房，三家电脑托管（电脑从档案池随机抽，见 agents/profiles）。"""
import os, random, sys, time
from dataclasses import replace
from ..core.rules import DEFAULT_RULES
from ..core.errors import Err
from ..core.tiles import tname, tcode
from .render import render, rel_label, settle_board
from .input import parse, parse_exchange, prompt
from .screen_reader import speak_view, speak_prompt

class Screen:
    """统一输出：可选清屏、可选日志文件（append）。"""

    def __init__(self, log_path=None, clear=True):
        self.log_path = log_path
        self.clear_ok = clear
        self._fh = None
        self._latest = None
        self.latest_path = None
        if log_path:
            try:
                self._fh = open(log_path, 'a', encoding='utf-8')
            except OSError as e:
                print(f'[警告] 无法写入日志 {log_path}: {e}')
                log_path = self.log_path = None
        if self._fh:
            # 同时维护一份 latest.log，找日志不用记时间戳文件名
            self.latest_path = os.path.join(os.path.dirname(log_path), 'latest.log')
            try:
                self._latest = open(self.latest_path, 'w', encoding='utf-8')
            except OSError:
                self._latest = None
            head = (f'===== mjpilot 对局开始 =====\n'
                    f'# 日志文件: {log_path}\n')
            self._fh.write(head)
            if self._latest:
                self._latest.write(head)
            print(f'[日志] {log_path}')
            if self.latest_path:
                print(f'[日志] 最新一局另有副本: {self.latest_path}')
            sys.stdout.flush()

    def write(self, text=''):
        print(text)
        for fh in (self._fh, self._latest):
            if fh:
                fh.write(text + '\n')
                fh.flush()

    def clear(self):
        if self.clear_ok:
            print('\033[2J\033[H', end='', flush=True)

    def close(self):
        for fh in (self._fh, self._latest):
            if fh:
                fh.write('===== 对局结束 =====\n')
                fh.close()
        self._fh = self._latest = None


MELD_CN = {'pung': '碰', 'kong_direct': '杠', 'kong_add': '杠', 'kong_an': '暗杠'}
SUIT_CN = '条筒万'
SEATS = '东南西北'


SEAT_CN = '东南西北'


def _from_cn(view: dict, p: dict, me: int) -> str | None:
    """放炮者称呼：自己显示「你」，他人显示「南家」这种。"""
    src = p.get('win_from')
    if src is None:
        return None
    return '你' if src == me else f'{SEAT_CN[src % 4]}家'


def build_view(game, seat: int, nick: str, reveal: bool = False) -> dict:
    """内核 view -> 渲染器形状。他人只给花色与张数，不给残留（局后才揭手牌）。"""
    v = game.view(seat, reveal=reveal or getattr(game, 'over', False))
    players = []
    for p in v['players']:
        mine = p['seat'] == seat
        players.append({
            'seat': p['seat'],
            'seat_cn': SEATS[p['seat']],
            'rel': rel_label(p['seat'], seat, len(v['players'])),
            'nick': nick if mine else p['nick'],
            'hand_count': p['hand_count'],
            'meld_count': p['meld_count'],
            'total': p['hand_count'] + p['meld_count'],
            'missing_cn': SUIT_CN[p['missing']] if p['missing'] is not None else '未定',
            'missing_residue': (v['me']['residue'] if mine else None),
            'melds': [{'kind': m['kind'],
                       'kind_cn': MELD_CN.get(m['kind'], m['kind']),
                       'tile': m['tile']} for m in p['melds']],
            **({'hand': p['hand']} if 'hand' in p else {}),
            'hosted': p['seat'] != seat,
            'won': p['won'], 'win_tile': p.get('win_tile'),
            'win_from_cn': _from_cn(v, p, seat), 'selfdraw': p.get('win_from') is None and p['won'],
        })
    me = players[seat]
    counts = v['me']['hand']
    me['hand'] = [t for t in range(len(counts)) for _ in range(counts[t])]
    me['melds'] = [{'kind': m['kind'], 'kind_cn': MELD_CN.get(m['kind'], m['kind']),
                    'tile': m['tile']} for m in v['me']['melds']]
    if getattr(game, 'over', False):
        # 结算用：花猪 / 查叫标记（局中不暴露）
        pigs = set(game.pigs()) if hasattr(game, 'pigs') else set()
        callers, no_call = (game.check_call() if hasattr(game, 'check_call')
                            else ({}, []))
        for pl in players:
            pl['residue'] = game.players[pl['seat']].residue()
            if pl['seat'] in pigs:
                pl['pig'] = True
            if pl['seat'] in callers:
                pl['caller_fan'] = callers[pl['seat']]
            if pl['seat'] in no_call:
                pl['no_call'] = True
    dealer = getattr(game, 'dealer', 0) % 4
    dealer_name = '你' if dealer == seat else next(
        (pl['nick'] for pl in players if pl['seat'] == dealer), '?')
    return {
        'room': v.get('room', 'LOCAL'), 'round': v.get('round', 1),
        'dealer': dealer, 'dealer_name': dealer_name,
        'wall_left': v['wall_left'], 'your_turn': v.get('your_turn', False),
        'players': players, 'river': v['river'],
        'river_rows': v.get('river_rows'), 'cur_row': v.get('cur_row'),
        'cur_round': v.get('cur_round', 1), 'me': me,
        'hint': prompt(v.get('actions', []), v['me']['hand_count']),
        'phase': v.get('phase'),
    }


def _draw(game, seat, nick, args, summary='', detail=None, out=None,
          board=None):
    v = build_view(game, seat, nick)
    w = out.write if out else print
    if getattr(args, 'screen_reader', False):
        for line in speak_view(v):
            w(line)
        if v.get('hint'):
            w(speak_prompt(v['hint']))
    else:
        w('\n'.join(render(v, args.width,
                            settle_summary=summary, settle_lines=detail,
                            board=board)))


def settle_rows(game, names) -> tuple[str, list[str]]:
    """返回 (一行摘要, 逐笔明细)。明细按「谁对谁付多少」列。"""
    delta = getattr(game, 'delta', {}) or {}
    summary = '本局: ' + '  '.join(
        f'{names.get(k, k)} {v:+d}' for k, v in sorted(delta.items())) if delta else '本局结束'
    rows = []
    cap = game.rules.cap_fan
    for w in getattr(game, 'win_log', []) or []:
        fan = w.get('capped', 0)
        unit = 2 ** min(fan, cap) + (game.rules.selfdraw_bonus if w['selfdraw'] else 0)
        who = names.get(w['seat'], w['seat'])
        via = '自摸' if w['selfdraw'] else f"点炮( {names.get(w.get('from'), '?')} )"
        for p in (w.get('payers') or []):      # 内核在胡牌当时记账，直接用
            if p is None:
                continue
            rows.append(f"{who} 胡 {' '.join(w.get('types') or [])} {fan}番 {via} ← {names.get(p, p)} 付 {unit}")
    for k in getattr(game, 'kong_log', []) or []:
        who = names.get(k['actor'], k['actor'])
        kind = {'kong_an': '暗杠', 'kong_add': '贴杠', 'kong_direct': '打杠'}.get(k['kind'], k['kind'])
        for p, pts in (k.get('payers') or {}).items():
            rows.append(f"{who} {kind} {tcode(k['tile'])} ← {names.get(p, p)} 付 {pts}")
    # 流局：花猪 → 查叫（顺序固定，v7 §3.7）
    if getattr(game, 'is_liuju', lambda: False)():
        pigs = game.pigs()
        callers, no_call = game.check_call()
        for ps in pigs:
            others = [q.seat for q in game.players if q.seat != ps]
            rows.append(f"{names.get(ps, ps)} 花猪（缺门残留 {game.players[ps].residue()} 张）"
                        f" ← 赔 " + '/'.join(names.get(o, o) for o in others)
                        + f" 各 {game.rules.pig_points}")
        for seat, fan in callers.items():
            rows.append(f"{names.get(seat, seat)} 听牌，理论最大 {fan} 番")
        for seat in no_call:
            pays = '、'.join(f"{names.get(w, w)} {2 ** min(f, game.rules.cap_fan)} 分（{f}番）"
                             for w, f in callers.items())
            rows.append(f"{names.get(seat, seat)} 无叫 ← 赔 {pays}" if pays
                        else f"{names.get(seat, seat)} 无叫（无人听牌，不赔付）")
        if pigs or callers or no_call:
            rows.append('（流局：先查花猪，再查叫；杠分按规则退回）')
    if not rows:
        rows.append('（本局无胡牌、无杠）')
    return summary, rows


UI_HINT = 'q 退出'


def describe_events(seat: int, evs: list[dict]) -> str:
    """把一次 apply 产出的事件压成一行：各家出牌/碰杠/胡合并显示。"""
    parts = []
    for ev in evs:
        e = ev.get('e')
        who = SEATS[ev.get('seat', seat) % 4]
        if e == 'discard':
            parts.append(f'{who} 打 {tcode(ev["tile"])}')
        elif e == 'kong':
            parts.append(f'{who} {MELD_CN.get(ev["kind"], "杠")} {tcode(ev["tile"])}')
        elif e == 'claim':
            parts.append(f'{who} {MELD_CN.get(ev["kind"], "碰")} {tcode(ev["tile"])}')
        elif e == 'exchange_done':
            parts.append('换三张完成')
        elif e == 'win':
            how = '自摸' if ev.get('selfdraw') else '点炮'
            parts.append(f'{who} 胡！{tcode(ev["tile"])} {how} {" ".join(ev.get("types") or [])} {ev.get("capped")} 番')
    return '   '.join(parts)


def _ask(options, hand_len, screen_reader=False, ui=True):
    while True:
        try:
            raw = input('输入: ' if screen_reader else '> ')
        except EOFError:
            raise Err('E_EOF', '输入结束')
        key = raw.strip().lower()
        if ui and key in ('q', 'quit', 'exit'):
            return {'kind': '__ui', 'cmd': 'quit'}
        try:
            return parse(raw, hand_len, options)
        except Err as e:
            hint = f'（{UI_HINT}）' if ui else ''
            print(f'! {e.msg}{hint}')


def _solo_opponents(args, seed: int):
    """按档案随机抽三家电脑（design/16 §3.4）。

    返回 `(nicks, agents, seats_pid)`：`seats_pid` 是 座位 -> 档案 id，用于结算后回写战绩。
    `--ai-style random` 会无视档案里的模板，每个座位现抽一个已注册模板。
    档案不可用（目录只读、池子空）时回落到「三台固定电脑」，不影响开局。
    """
    from ..store.profiles import ensure_profiles
    from ..agents.profiles import pick_profiles
    from ..agents.rule_ai import make_agent
    from ..agents.styles import names as style_names

    level_opt = getattr(args, 'ai_level', 'auto') or 'auto'
    style_opt = getattr(args, 'ai_style', 'mixed') or 'mixed'
    show_style = bool(getattr(args, 'ai_show_style', False))
    prof_path = getattr(args, 'ai_profiles', None)
    picker = random.Random(seed * 7 + 13)

    picked = []
    try:
        picked = pick_profiles(picker, 3, style=style_opt, path=prof_path)
    except OSError:                                   # 档案目录不可写：退回固定电脑
        picked = []

    if len(picked) < 3:
        level = 'normal' if level_opt == 'auto' else level_opt
        nicks = ['电脑A', '电脑B', '电脑C']
        agents = {s: make_agent(level, rng=random.Random(seed * 31 + s)) for s in (1, 2, 3)}
        return nicks, agents, {}

    agents, nicks, seats_pid = {}, [], {}
    used: dict[str, int] = {}
    for seat, prof in zip((1, 2, 3), picked):
        if style_opt == 'random':                     # 现抽模板：风格不跟档案
            prof = replace(prof, style=picker.choice(style_names()),
                           seed=picker.randrange(1 << 30))
        if level_opt != 'auto':                       # 临场指定难度
            prof = replace(prof, level=level_opt)
        agents[seat] = prof.make_agent()
        seats_pid[seat] = prof.id
        label = prof.nick
        if label in used:                             # 同昵称的档案加序号，名牌不重
            used[label] += 1
            label = f'{label}{used[label]}'
        else:
            used[label] = 1
        nicks.append(f'{label}({prof.style_name})' if show_style else label)
    return nicks, agents, seats_pid


def totals_line(names: dict, totals: list[int]) -> str:
    """累计记分的一行文字（跨轮累加，按座位顺序）。"""
    return '累计: ' + '  '.join(
        f'{names[s]} {totals[s]:+d}' for s in range(4) if s in names)


def _round_log_path(base: str | None, round_no: int) -> str | None:
    """持续游戏时每局一个日志文件；第 1 局沿用原路径。"""
    if not base or round_no <= 1:
        return base
    root, ext = os.path.splitext(base)
    return f'{root}-r{round_no}{ext}'


def _edit_opponents(directory, rows):
    import json
    import tempfile
    from ..store.opponents import AVATARS, clean_name
    print('单机对手设置 · 回车保留，名字输入 - 恢复随机，头像输入 0 恢复默认。')
    print('头像：0 默认  ' + '  '.join(f'{i} {icon}' for i, icon in enumerate(AVATARS) if i))
    for seat, row in zip(('右手（南）', '对家（西）', '左手（北）'), rows):
        while True:
            name = input(f"{seat} 名字 [{row['name'] or '随机'}]（最多4字）：").strip()
            if not name:
                break
            if name == '-':
                row['name'] = ''
                break
            if clean_name(name) == name:
                row['name'] = name
                break
            print('请输入 1 到 4 个可见字符。')
        while True:
            choice = input(f"头像 [{row['avatar'] or '默认'}]（0–8）：").strip()
            if not choice:
                break
            if choice in '012345678' and len(choice) == 1:
                row['avatar'] = AVATARS[int(choice)]
                break
            print('请输入 0 到 8 的编号。')
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=directory, encoding='utf-8', delete=False) as f:
        json.dump(rows, f, ensure_ascii=False)
    os.replace(f.name, directory / 'opponents.json')


def run_solo(args, rules=DEFAULT_RULES):
    from ..core.state import Game
    from ..core.rotation import next_dealer
    from ..store.profiles import record_result, ensure_profiles
    from ..agents.profiles import roster_text
    base_seed = args.seed if args.seed is not None else random.randrange(1 << 30)

    if getattr(args, 'ai_roster', False):              # --ai-roster：只看档案池
        print(roster_text(ensure_profiles(getattr(args, 'ai_profiles', None))))
        return 0

    from pathlib import Path
    from ..store.profiles import profile_path
    from ..store.opponents import load_opponents, display_names
    directory = Path(profile_path(getattr(args, 'ai_profiles', None))).parent
    rows = load_opponents(directory)
    if getattr(args, 'edit_opponents', False):
        try:
            _edit_opponents(directory, rows)
        except (EOFError, KeyboardInterrupt):
            print('已取消，未保存。')
            return 0
        except OSError as exc:
            print(f'无法保存对手设置：{exc}')
            return 1
    nicks, agents, seats_pid = _solo_opponents(args, base_seed)
    nicks = [row['avatar'] + name for row, name in zip(rows, display_names(nicks, rows))]
    me = 0
    nick = '你'
    clear = (not getattr(args, 'no_clear', False)
             and not getattr(args, 'screen_reader', False)
             and sys.stdout.isatty())
    base_log = getattr(args, 'log', None)
    style_note = getattr(args, 'ai_style', 'mixed') or 'mixed'
    totals = [0, 0, 0, 0]
    dealer = 0
    round_no = 1
    seed = base_seed

    while True:
        game = Game(seed=seed, rules=rules, nicks=['你'] + nicks, dealer=dealer)
        game.round = round_no
        log_path = _round_log_path(base_log, round_no)
        out = Screen(log_path, clear=clear)
        names = {p.seat: game.nicks[p.seat] for p in game.players}
        out.write(f'[单机] 第 {round_no} 局 · 种子 {seed} · 对手 {"/".join(nicks)}'
                  f' · 风格 {style_note} · 庄家 {names.get(dealer, "?")} · q 退出')
        if log_path:                                  # 风格只进日志，不进名牌
            for seat, prof_id in sorted(seats_pid.items()):
                out.write(f'[AI] 座位 {seat} 档案 {prof_id}')

        pending: list[str] = []

        def show(**kw):
            out.clear()
            if pending:                       # 先列本轮动作，再出牌面
                out.write('  ' + '   '.join(pending))
                pending.clear()
            _draw(game, me, nick, args, out=out, **kw)

        while not game.over:
            seat = next((s for s in range(4) if game.actions(s)), None)
            if seat is None:
                break
            opts = game.actions(seat)
            if game.phase == 'exchange' and seat == me:
                show()
                out.write('请换三张（选3张同花色牌的位置，如 1 2 3）')
                while True:
                    try:
                        raw = input('> ').strip()
                    except EOFError:
                        out.write('\n[输入结束] 未换牌，本局中止')
                        out.close()
                        return 0
                    hand_ids = [t for t in range(27)
                                for _ in range(game.players[me].hand[t])]
                    try:
                        act = parse_exchange(raw, hand_ids)
                    except Err as e:
                        out.write(f'! {e.msg}')
                        continue
                    evs = game.apply(me, act)
                    out.write('  ' + describe_events(me, evs))
                    break
                continue
            if game.phase == 'miss' and seat == me:
                show()
                out.write('请定缺（看上面这手牌）: t=条 g=筒 w=万')
                while True:
                    try:
                        raw = input('> ').strip().lower()
                    except EOFError:
                        out.write('\n[输入结束] 未定缺，本局中止')
                        out.close()
                        return 0
                    if raw[:1] in ('t', 'g', 'w', '条', '筒', '万'):
                        sv = {'t': 0, 'g': 1, 'w': 2, '条': 0, '筒': 1, '万': 2}[raw[:1]]
                        evs = game.apply(me, {'kind': 'miss', 'suit': sv})
                        out.write('  ' + describe_events(me, evs))
                        break
                    out.write('! 只能输入 t/g/w')
                continue
            if seat == me:
                show()
                try:
                    act = _ask(opts, game.players[me].hand_count, args.screen_reader)
                except Err as e:
                    if e.code == 'E_EOF':
                        out.write('\n[输入结束] 本局中止，显示当前结算')
                        break
                    raise
                if act.get('kind') == '__ui':
                    out.write('[退出] 本局中止')
                    break
            else:
                act = agents[seat].decide(game.view(seat))
                time.sleep(0.02)
            try:
                evs = game.apply(seat, act)
            except Err as e:
                if seat == me:
                    out.write(f'! {e.msg}')
                    continue
                raise
            line = describe_events(seat, evs)
            if line:
                pending.append(line)
            # 有人胡 → 立刻按「刚轮到他」的状态重画，不等到下一批动作
            if any(e['e'] == 'win' for e in evs):
                show()

        if not game.over:
            out.write('\n[本局中止] 未打完，不结算')
            out.close()
            return 0
        # 流局也可能一胡没开（纯查叫），所以只要真正结束就必须结算
        game.settle()
        if seats_pid:                                     # 回写档案战绩（风格/档位不变）
            try:
                pool = ensure_profiles(getattr(args, 'ai_profiles', None))
                record_result(pool, game.delta or {}, seats=seats_pid,
                              path=getattr(args, 'ai_profiles', None))
            except OSError:
                pass
        for s_, v_ in (game.delta or {}).items():
            if 0 <= s_ < 4:
                totals[s_] += v_
        summary, detail = settle_rows(game, names)
        board = settle_board(build_view(game, me, nick), game.delta or {},
                             game.win_log, max(46, args.width) - 6)
        detailed = False
        need_draw = True
        again = False
        if log_path:
            out.write(f'[日志] 本局已记录到 {log_path}')
        while True:
            if need_draw:
                out.clear()
                _draw(game, me, nick, args, out=out, board=board,
                      summary=summary, detail=detail if detailed else None)
                out.write(f"  [{'明细' if detailed else '简要'}]  D 切换   N 下一局   Q 退出")
                out.write('  ' + totals_line(names, totals))
                need_draw = False
            try:
                key = input('> ').strip().lower()
            except EOFError:
                break
            if key == 'd':
                detailed = not detailed
                need_draw = True
            elif key in ('n', 'r'):
                again = True
                break
            elif key in ('q', ''):
                break
        out.close()
        report = write_replay_report(args, log_path)      # 每局自动生成复盘
        if report:
            print(f'[复盘] {report}')
        if not again:
            return 0
        dealer = next_dealer(game)
        round_no += 1
        seed = (base_seed + round_no - 1) & 0xFFFFFFFF


def write_replay_report(args, log_path: str | None) -> str | None:
    """本局结束顺手生成 Markdown 复盘；`--no-replay-report` 或没日志时返回 None。

    复盘失败一律吞掉——它只是「附赠品」，不能影响退出码或让牌局看起来出错。
    """
    if not log_path or getattr(args, 'no_replay_report', False):
        return None
    try:
        from ..replay_report import default_profiles_path, write_report
        return write_report(
            log_path,
            profiles_path=getattr(args, 'ai_profiles', None) or default_profiles_path(log_path))
    except Exception as e:                            # noqa: BLE001 - 附赠品失败不致命
        print(f'[复盘] 生成失败：{e}')
        return None
