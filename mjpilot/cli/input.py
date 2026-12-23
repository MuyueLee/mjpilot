"""输入解析：把一行按键变成动作 dict。纯函数，便于测试。"""
from ..core.errors import Err

KEYS = {'p': 'pung', 'k': 'kong', 'h': 'win', ' ': 'pass', '': 'pass'}

# 引擎产出的杠种类：k 键要落到真正可用的那一个，而不是抽象的 'kong'
KONG_KINDS = ('kong_direct', 'kong_an', 'kong_add', 'kong')
KIND_CN = {'pung': '碰', 'kong': '杠', 'kong_direct': '杠', 'kong_an': '暗杠',
           'kong_add': '贴杠', 'win': '胡', 'pass': '过'}


def resolve_kind(kind: str, options) -> str | None:
    """把按键映射成 options 里真实存在的动作名；不可用返回 None。"""
    if kind in options:
        return kind
    if kind == 'kong':
        for k in KONG_KINDS:
            if k in options:
                return k
    return None

MISS_KEYS = {'t': 0, 'g': 1, 'w': 2, '条': 0, '筒': 1, '万': 2}


def parse_exchange(line: str, hand_ids: list[int]) -> dict:
    """换三张：输入 3 个位置（如 ``1 2 3``），换算成三张同花色牌 id。"""
    text = line.strip().replace(',', ' ').replace('，', ' ')
    parts = text.split()
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise Err('E_BAD_EXCHANGE', '请输入恰好 3 个牌位置，如 1 2 3')
    idx = [int(p) for p in parts]
    if any(i < 1 or i > len(hand_ids) for i in idx):
        raise Err('E_BAD_TILE', f'换三张位置须在 1-{len(hand_ids)}')
    if len(set(idx)) != 3:
        raise Err('E_BAD_EXCHANGE', '三个位置必须不同')
    tiles = [hand_ids[i - 1] for i in idx]
    if len({t // 9 for t in tiles}) != 1:
        raise Err('E_BAD_EXCHANGE', '换三张的三张牌必须同一花色')
    return {'kind': 'exchange', 'tiles': tiles}


def parse(line: str, hand_len: int, options: list[str]) -> dict:
    """options 是该座位合法动作列表；非法抛 Err。"""
    s = line.strip()
    if options == ['miss']:
        key = s[:1].lower()
        if key in MISS_KEYS:
            return {'kind': 'miss', 'suit': MISS_KEYS[key]}
        raise Err('E_BAD_SUIT', '定缺只能输入 t/g/w')
    if s in KEYS:
        kind = resolve_kind(KEYS[s], options)
        if kind is None:
            raise Err('E_NO_ACTION', f'当前不能{KIND_CN.get(KEYS[s], KEYS[s])}')
        return {'kind': kind}
    if s.isdigit():
        n = int(s)
        if 1 <= n <= hand_len and 'discard' in options:
            return {'kind': 'discard', 'index': n - 1}
        raise Err('E_BAD_TILE', f'没有第 {n} 张牌')
    raise Err('E_BAD_INPUT', f'看不懂: {line!r}（1-{hand_len} 或 p/k/h/空格）')

KONG_OPTS = ('kong', 'kong_direct', 'kong_an', 'kong_add')


def prompt(options: list[str], hand_len: int) -> str:
    """把合法动作渲染成一行按键提示。"""
    if options == ['exchange']:
        return '换三张: 输入3个同花色牌的位置（如 1 2 3）'
    if options == ['miss']:
        return '定缺: t=条 g=筒 w=万'
    opts = set(options)
    keys = [f'1-{hand_len} 打牌'] if 'discard' in opts else []
    if 'pung' in opts:
        keys.append('p 碰')
    if opts & set(KONG_OPTS):
        keys.append('k 杠')
    if 'win' in opts:
        # 胡与碰/杠同时可选：说明后果（v7 §2.4 胡优先）
        if 'pung' in opts:
            keys.append('h 胡（优先；选碰即放弃本次胡）')
        elif opts & set(KONG_OPTS):
            keys.append('h 胡（优先；选杠即放弃本次胡，可等补牌）')
        else:
            keys.append('h 胡')
    if 'pass' in opts:
        keys.append('空格 过')
    return '  '.join(keys)

