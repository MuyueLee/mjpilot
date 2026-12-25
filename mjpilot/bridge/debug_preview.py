"""开发预览状态（仅 debug 工具使用，不属于生产 bridge）。"""
from __future__ import annotations

import json

from .. import __version__


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def debug_preview(kind: str = 'window') -> str:
    """开发预览：返回一份合成的状态，供 UI 检查碰/杠/胡/过 等浮层（不参与真实对局）。"""
    if kind == 'settle':
        # 示例局：南家（何叔）自摸清大对 3 番；随后牌墙摸完流局 → 查叫 + 退杠
        #   东（你）缺条、未听；南（何叔）胡；西（三妹）缺万、听清一色 3 番；
        #   北（王婶）缺万、未听（暗杠 4条），无叫退回杠分；无人花猪。
        from ..core.score import settle_detail as _settle_detail

        def _m(kind_, tile, cn):
            return {'kind': kind_, 'kind_cn': cn, 'tile': tile}

        hands = {
            0: [9, 11, 13, 15, 16, 16, 17, 20, 24, 24, 24, 26, 26],   # 13 张，未听
            1: [9, 9, 9, 10, 10, 10, 11, 11, 11, 12, 12, 12, 13],      # 13 张 + 胡牌张 13
            2: [0, 0, 0, 1, 2, 3, 6, 7, 8, 4],                          # 10 张 + 碰 5
            3: [0, 4, 4, 7, 12, 12, 15, 16, 17, 17],                    # 10 张 + 暗杠 3
        }
        melds = {0: [], 1: [], 2: [_m('pung', 5, '碰')], 3: [_m('kong_an', 3, '暗杠')]}
        missing = [0, 0, 2, 2]                 # 缺条 / 缺条 / 缺万 / 缺万
        nicks = ['你', '何叔', '三妹', '王婶']
        win_types = ['清大对', '大对子', '清一色']
        wins = [{'seat': 1, 'tile': 13, 'types': list(win_types), 'fan': 3,
                 'capped': 3, 'selfdraw': True, 'from': -1, 'payers': [0, 2, 3]}]
        kong_log = [{'kind': 'kong_an', 'actor': 3, 'tile': 3,
                     'payers': {0: 2, 1: 2, 2: 2}, 'transfer': False}]
        callers = {2: 3}
        no_call = [0, 3]
        res = _settle_detail(
            winners=wins, kong_log=kong_log, pig=None,
            callers=callers, no_call=no_call,
            players=[{'seat': s, 'won': s == 1, 'missing': missing[s], 'residue': 0}
                     for s in range(4)])
        delta = {s: int(res['delta'].get(s, 0)) for s in range(4)}
        desc = {0: '未胡·未听', 1: '清大对 大对子 清一色 3番 自摸',
                2: '未胡·听3番', 3: '未胡·未听'}
        rows_ = []
        for s in range(4):
            rows_.append({'seat': s, 'nick': nicks[s], 'delta': delta[s],
                          'desc': desc[s], 'won': s == 1,
                          'melds': melds[s], 'hand': list(hands[s]),
                          'hand_count': len(hands[s]), 'missing': missing[s]})
        players_ = []
        for r_ in rows_:
            players_.append({'seat': r_['seat'], 'nick': r_['nick'],
                             'hand_count': r_['hand_count'], 'missing': r_['missing'],
                             'won': r_['won'],
                             'win_tile': 13 if r_['won'] else -1,
                             'win_from': -1,
                             'melds': r_['melds'], 'score': r_['delta']})
        totals = [delta[s] for s in range(4)]
        return _json({
            'ok': True, 'version': __version__, 'round': 3, 'dealer': 0, 'wall_left': 0,
            'phase': 'over', 'turn': -1, 'over': True, 'settled': True,
            'totals': totals, 'players': players_,
            'me': {'seat': 0, 'nick': '你', 'hand_count': 13, 'missing': 0, 'residue': 0,
                   'melds': [], 'suit_counts': [0, 7, 6]},
            'hand': list(hands[0]), 'drawn': -1, 'actions': [], 'window': None, 'kongs': [],
            'river': [[5, 13], [9, 20, 2], [11], [1, 18, 6]],
            'last_discard': None,
            'message': '流局 · 查叫结算', 'messages': [],
            'settle': {
                'delta': {str(k): v for k, v in delta.items()},
                'totals': totals, 'liuju': True, 'next_dealer': 1,
                'pigs': [], 'callers': {'2': 3}, 'no_call': [0, 3],
                'wins': wins, 'rows': rows_,
                'ledger': [{'from': int(it['from']), 'to': int(it['to']),
                            'points': int(it['points']), 'kind': str(it.get('kind', '')),
                            'reason': str(it.get('reason', ''))}
                           for it in (res.get('items') or [])],
            },
        })
    if kind in ('miss', 'exchange'):
        phase = 'exchange' if kind == 'exchange' else 'miss'
        miss_hand = [0, 1, 2, 3, 4, 9, 10, 11, 12, 18, 20, 22, 26]   # 条5 / 筒4 / 万4
        miss_players = [
            {'seat': s, 'nick': nick, 'hand_count': 13, 'missing': -1, 'won': False,
             'win_tile': -1, 'win_from': -1, 'melds': [], 'score': 0}
            for s, nick in enumerate(['你', '何叔', '三妹', '王婶'])
        ]
        return _json({
            'ok': True, 'version': __version__, 'round': 1, 'dealer': 0, 'wall_left': 55,
            'phase': phase, 'turn': 0, 'over': False, 'settled': False,
            'totals': [0, 0, 0, 0], 'players': miss_players,
            'me': {'seat': 0, 'nick': '你', 'hand_count': 13, 'missing': -1, 'residue': 0,
                   'melds': [], 'suit_counts': [5, 4, 4]},
            'hand': list(miss_hand), 'drawn': -1,
            'actions': ['exchange'] if phase == 'exchange' else ['miss'],
            'window': None, 'kongs': [], 'river': [[], [], [], []],
            'last_discard': None,
            'message': '', 'messages': [],
        })
    hand = [0, 3, 7, 11, 14, 18, 20, 21, 22, 23, 24, 25, 26, 13]
    players = [
        {'seat': 0, 'nick': '你', 'hand_count': 14, 'missing': 0, 'won': False,
         'win_tile': -1, 'win_from': -1,
         'melds': [{'kind': 'pung', 'kind_cn': '碰', 'tile': 20, 'from': -1}], 'score': 6},
        {'seat': 1, 'nick': '何叔', 'hand_count': 10, 'missing': 2, 'won': False,
         'win_tile': -1, 'win_from': -1,
         'melds': [{'kind': 'pung', 'kind_cn': '碰', 'tile': 5, 'from': -1}], 'score': -2},
        {'seat': 2, 'nick': '三妹', 'hand_count': 13, 'missing': 1, 'won': False,
         'win_tile': -1, 'win_from': -1, 'melds': [], 'score': 0},
        {'seat': 3, 'nick': '王婶', 'hand_count': 11, 'missing': 2, 'won': True,
         'win_tile': 9, 'win_from': 0,
         'melds': [{'kind': 'kong_add', 'kind_cn': '贴杠', 'tile': 3, 'from': -1}], 'score': -4},
    ]
    d = {
        'ok': True, 'version': __version__, 'round': 3, 'dealer': 1, 'wall_left': 31,
        'phase': 'window', 'turn': 0, 'over': False, 'settled': False,
        'totals': [6, -2, 0, -4], 'players': players,
        'me': {'seat': 0, 'nick': '你', 'hand_count': 14, 'missing': 0, 'residue': 3,
               'melds': [{'kind': 'pung', 'kind_cn': '碰', 'tile': 20, 'from': -1}],
               'suit_counts': [3, 5, 5]},
        'hand': hand, 'drawn': -1, 'actions': ['win', 'pung', 'pass'],
        'window': {'tile': 7, 'from': 1, 'left': 8},
        'kongs': [], 'river': [[5, 13], [9, 20, 2], [11], [1, 18, 6]],
        'last_discard': {'seat': 1, 'tile': 7},
        'message': '何叔 打出 2条', 'messages': []
    }
    if kind == 'table':
        # 普通行牌预览（无响应窗口）：上方玩家带一组副露，供界面检查
        d['phase'] = 'play'
        d['actions'] = ['discard']
        d['window'] = None
        d['message'] = '轮到你出牌'
        d['players'][2]['melds'] = [{'kind': 'pung', 'kind_cn': '碰', 'tile': 6, 'from': -1}]
        d['players'][2]['hand_count'] = 10
    if kind == 'kongs':
        # 杠型预览：暗杠 / 补杠 / 打杠（打杠带来源座位）
        d['phase'] = 'play'
        d['actions'] = ['discard']
        d['window'] = None
        d['message'] = '轮到你出牌'
        d['players'][0]['melds'] = [
            {'kind': 'kong_direct', 'kind_cn': '打杠', 'tile': 20, 'from': 1}]
        d['players'][1]['melds'] = [
            {'kind': 'kong_add', 'kind_cn': '贴杠', 'tile': 5, 'from': 2}]
        d['players'][2]['melds'] = [
            {'kind': 'kong_an', 'kind_cn': '暗杠', 'tile': 6, 'from': -1}]
        d['players'][3]['melds'] = [
            {'kind': 'kong_direct', 'kind_cn': '打杠', 'tile': 3, 'from': 2}]
        d['me']['melds'] = d['players'][0]['melds']
        d['hand'] = list(hand[:10])
        d['me']['hand_count'] = 10
        for p in d['players']:
            p['hand_count'] = 10
    if kind == 'win':
        # 胡牌播报预览：先载入 table 建立基线，再用本状态模拟“你放炮、何叔/三妹一炮双响”
        d['_preview_win_hold'] = True
        d['phase'] = 'play'
        d['turn'] = 2
        d['actions'] = []
        d['window'] = None
        d['last_discard'] = None
        d['message'] = ''
        for seat in (1, 2):
            d['players'][seat]['won'] = True
            d['players'][seat]['win_tile'] = 13
            d['players'][seat]['win_from'] = 0
    if kind == 'selfwin':
        # 自己可自摸预览：显示「可以自摸！」与「胡·自摸」按钮
        d['phase'] = 'play'
        d['turn'] = 0
        d['actions'] = ['win', 'discard']
        d['window'] = None
        d['message'] = '可以自摸！'
    return _json(d)
