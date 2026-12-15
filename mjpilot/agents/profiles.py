"""agents.profiles — 电脑玩家档案（风格与个体种子落盘，长期不变）。

口径：`design/16-电脑玩家策略规则.md` §3.4。一个档案 = 一个「固定的对手」：

| 字段 | 含义 |
|---|---|
| `id` | 稳定标识（`p01`…），与昵称解耦 |
| `nick` | 显示名。**名字里不带风格**（风格只写日志） |
| `style` | 风格模板 key（`rational` / `efficiency` / 以后注册的任何模板） |
| `level` | 档位：算力（easy / normal / hard） |
| `seed` | 个体种子：决定该档案在模板内的具体权重，**永不变** |
| `games` / `wins` / `score` | 战绩，结算后累加 |

所以「同一台电脑」永远是同一个性格、同一个档位；单机开局时**随机抽三个档案**当对手，
不同局换人，同一个人不换性格。档案落在用户状态目录，跟日志同级：

- Linux/macOS：`$XDG_STATE_HOME/mjpilot/ai_profiles.json`（缺省 `~/.local/state/...`）
- Windows：`%LOCALAPPDATA%\\mjpilot\\ai_profiles.json`
"""

from __future__ import annotations

import json
import os
import random
import zlib
from dataclasses import dataclass, field, replace

from .styles import STYLES, names as style_names, resolve

#: 默认档案池的昵称（刻意做成普通人名，不带任何风格暗示）。
DEFAULT_NICKS: tuple[str, ...] = (
    '老李', '小陈', '阿强', '王婶', '大刘', '二娃',
    '张姐', '老周', '小马', '何叔', '三妹', '幺鸡',
)

#: 建池时的风格轮换顺序（12 人池 = 4 理性 / 4 效率 / 4 稳健）。
#: 老池（只有前两种）由 `ensure_profiles` 自动补齐缺的风格，见 `_top_up_styles`。
STYLE_CYCLE: tuple[str, ...] = ('rational', 'efficiency', 'steady')

#: 建池时的档位轮换（多数 normal，少量 hard/easy 当强弱差）。
LEVEL_CYCLE: tuple[str, ...] = ('normal', 'normal', 'hard', 'normal', 'easy')

PROFILE_VERSION = 1


def _crc(text: str) -> int:
    """稳定哈希（`hash()` 受 PYTHONHASHSEED 影响，不能用）。"""
    return zlib.crc32(str(text).encode('utf-8')) & 0xFFFFFFFF


def profile_path(path: str | None = None) -> str:
    """档案文件路径。显式 `path` 优先，否则走用户状态目录。"""
    if path:
        return os.path.abspath(os.path.expanduser(path))
    if os.name == 'nt':
        base = os.environ.get('LOCALAPPDATA') or os.path.join(
            os.path.expanduser('~'), 'AppData', 'Local')
    else:
        base = os.environ.get('XDG_STATE_HOME') or os.path.join(
            os.path.expanduser('~'), '.local', 'state')
    return os.path.join(base, 'mjpilot', 'ai_profiles.json')


@dataclass(frozen=True)
class Profile:
    """一个电脑玩家。冻结字段 = 性格不变量；战绩另存（`with_result`）。"""

    id: str
    nick: str
    style: str
    level: str
    seed: int
    games: int = 0
    wins: int = 0
    score: int = 0

    # -- 序列化 -----------------------------------------------------------
    def to_dict(self) -> dict:
        return {'id': self.id, 'nick': self.nick, 'style': self.style,
                'level': self.level, 'seed': self.seed,
                'games': self.games, 'wins': self.wins, 'score': self.score}

    @classmethod
    def from_dict(cls, raw: dict) -> 'Profile':
        try:                                          # 档案里可能存了已删除的模板
            style = resolve(str(raw.get('style') or 'efficiency')).key
        except ValueError:
            style = 'efficiency'
        level = str(raw.get('level') or 'normal')
        if level not in ('easy', 'normal', 'hard'):
            level = 'normal'
        seed = raw.get('seed')
        return cls(id=str(raw.get('id') or raw.get('nick') or 'p??'),
                   nick=str(raw.get('nick') or '电脑'),
                   style=style, level=level,
                   seed=int(seed) if isinstance(seed, int) else _crc(raw.get('nick', '')),
                   games=int(raw.get('games') or 0),
                   wins=int(raw.get('wins') or 0),
                   score=int(raw.get('score') or 0))

    # -- 派生 -------------------------------------------------------------
    @property
    def style_name(self) -> str:
        spec = STYLES.get(self.style)
        return spec.name if spec else self.style

    def tag(self) -> str:
        """日志用短标签：`老李/理性型/normal`。**不用于界面名牌。**"""
        return f'{self.nick}/{self.style_name}/{self.level}'

    def make_agent(self):
        """按档案造 agent：风格固定、参数由 `seed` 派生，因此长期不变。"""
        from .rule_ai import RuleAI
        return RuleAI(self.level, style=self.style, rng=random.Random(self.seed))

    def with_result(self, delta: int, won: bool) -> 'Profile':
        return replace(self, games=self.games + 1, wins=self.wins + (1 if won else 0),
                       score=self.score + int(delta))


def default_profiles(count: int = 12) -> list[Profile]:
    """造默认档案池：昵称取前 `count` 个，风格/档位按固定顺序轮换。"""
    out: list[Profile] = []
    for i in range(count):
        nick = DEFAULT_NICKS[i % len(DEFAULT_NICKS)]
        style = STYLE_CYCLE[i % len(STYLE_CYCLE)]
        level = LEVEL_CYCLE[i % len(LEVEL_CYCLE)]
        pid = f'p{i + 1:02d}'
        out.append(Profile(id=pid, nick=nick, style=style, level=level,
                           seed=_crc(f'{pid}:{nick}:{style}')))
    return out


# ------------------------------------------------------------------ 读写
def load_profiles(path: str | None = None) -> list[Profile]:
    """读档案；文件不存在/损坏返回空列表（损坏时顺手留一份 `.bak`）。"""
    target = profile_path(path)
    if not os.path.exists(target):
        return []
    try:
        with open(target, 'r', encoding='utf-8') as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        try:
            os.replace(target, target + '.bak')
        except OSError:
            pass
        return []
    items = raw.get('profiles') if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        if isinstance(item, dict):
            try:
                out.append(Profile.from_dict(item))
            except (TypeError, ValueError):
                continue
    return out


def save_profiles(profiles: list[Profile], path: str | None = None) -> str:
    """写档案（先写临时文件再替换，避免半截文件）。"""
    target = profile_path(path)
    os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
    payload = {'version': PROFILE_VERSION,
               'profiles': [p.to_dict() for p in profiles]}
    tmp = target + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    os.replace(tmp, target)
    return target


def ensure_profiles(path: str | None = None, minimum: int = 12) -> list[Profile]:
    """保证档案池至少 `minimum` 人；不足时补齐并落盘。"""
    profiles = load_profiles(path)
    if len(profiles) >= minimum:
        return profiles
    have = {p.id for p in profiles}
    for cand in default_profiles(max(minimum, len(DEFAULT_NICKS))):
        if len(profiles) >= minimum:
            break
        if cand.id in have:
            continue
        profiles.append(cand)
    profiles = _top_up_styles(profiles)
    _try_save(profiles, path)
    return profiles


def _top_up_styles(profiles: list[Profile]) -> list[Profile]:
    """给老档案池补上「新注册但池子里一个都没有」的风格。

    只**追加**、不改已有档案（档案与风格绑定不变）。新池本来就齐，走不到这里；
    老池会被补进来，id 顺延（p13…），昵称从名单里取下一个。
    """
    present = {p.style for p in profiles}
    missing = [st for st in STYLE_CYCLE if st not in present]
    if not missing:
        return profiles
    used_ids = {p.id for p in profiles}
    out = list(profiles)
    for i, style in enumerate(missing):
        n = len(out) + 1
        pid = f'p{n:02d}'
        while pid in used_ids:
            n += 1
            pid = f'p{n:02d}'
        used_ids.add(pid)
        nick = DEFAULT_NICKS[(len(out)) % len(DEFAULT_NICKS)]
        out.append(Profile(id=pid, nick=nick, style=style,
                           level=LEVEL_CYCLE[-1 - (i % 2)],
                           seed=_crc(f'{pid}:{nick}:{style}')))
    return out


def _try_save(profiles: list[Profile], path: str | None) -> bool:
    """尽力落盘：目录不可写时只是提示，不影响开局（返回是否写成功）。"""
    try:
        save_profiles(profiles, path)
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ 选人
def pick_profiles(rng: random.Random, count: int = 3, *,
                  profiles: list[Profile] | None = None,
                  style: str | None = None,
                  path: str | None = None) -> list[Profile]:
    """随机抽 `count` 个档案当对手（不重复）。

    `style` 给定时只在指定风格里抽（`random`/None = 混池）；抽不满时允许回退到混池，
    保证开局不会因为池子太小而报错。
    """
    pool = list(profiles if profiles is not None else ensure_profiles(path))
    if not pool:
        return []
    if style and style not in ('mixed', 'random', None):
        wanted = resolve(style).key
        narrowed = [p for p in pool if p.style == wanted]
        if narrowed:
            pool = narrowed
    rng = rng if rng is not None else random.Random()
    picked = rng.sample(pool, min(count, len(pool)))
    return picked


def record_result(profiles: list[Profile], deltas: dict[int, int], *,
                  seats: dict[int, str] | None = None,
                  path: str | None = None) -> list[Profile]:
    """把一局结果写回档案（`seats` 是 座位 -> 档案 id；缺省时按战绩顺序对应）。"""
    if not profiles or not deltas:
        return profiles
    by_id = {p.id: p for p in profiles}
    updated = []
    for pid, prof in by_id.items():
        delta = 0
        for seat, sid in (seats or {}).items():
            if sid == pid:
                delta = int(deltas.get(seat, 0))
                break
        updated.append(prof.with_result(delta, won=delta > 0))
    _try_save(updated, path)
    return updated


def roster_text(profiles: list[Profile]) -> str:
    """档案池一览（CLI `--ai-roster` 用）。"""
    lines = [f'档案 {len(profiles)} 人：']
    for p in profiles:
        lines.append(f'  {p.id}  {p.nick:<4} {p.style_name:<4} {p.level:<6} '
                     f'战绩 {p.games} 局 / 胜 {p.wins} / 净分 {p.score:+d}')
    return '\n'.join(lines)


__all__ = [
    'Profile', 'DEFAULT_NICKS', 'STYLE_CYCLE', 'LEVEL_CYCLE',
    'profile_path', 'default_profiles', 'load_profiles', 'save_profiles',
    'ensure_profiles', 'pick_profiles', 'record_result', 'roster_text',
]
