"""档案文件的 I/O 适配层。

`agents.profiles` 只保留档案模型与纯逻辑；文件的读写、路径解析、损坏备份在本模块。
平台/CLI 可替换为别的存储实现；本模块默认是本地 JSON 文件。
"""
from __future__ import annotations

import json
import os

from ..agents.profiles import (
    DEFAULT_NICKS,
    PROFILE_VERSION,
    Profile,
    _top_up_styles,
    default_profiles,
)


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
    try_save(profiles, path)
    return profiles


def try_save(profiles: list[Profile], path: str | None) -> bool:
    """尽力落盘：目录不可写时只是提示，不影响开局（返回是否写成功）。"""
    try:
        save_profiles(profiles, path)
        return True
    except OSError:
        return False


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
    try_save(updated, path)
    return updated


__all__ = [
    'profile_path', 'load_profiles', 'save_profiles', 'ensure_profiles',
    'try_save', 'record_result',
]
