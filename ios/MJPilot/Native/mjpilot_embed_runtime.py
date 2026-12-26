"""mjpilot_embed_runtime — C 嵌入层与 mjpilot 之间的薄分发层。

设计边界（重要）：
* 本模块**不含任何规则、番型、计分、AI 或状态机**；它只做两件事：
  1. 把 C 嵌入层（mjpilot_embed.c）的调用原样转发给 `mjpilot.contract` / `mjpilot.bridge`；
  2. 把 Python 异常整理成稳定的 JSON 信封，供 Swift 侧解码，避免 C 里反复拼错误字符串。
* 唯一的算法入口仍然是 `mjpilot.bridge`（mobile-view/v1）与 `mjpilot.contract.selftest`。
* 随 App 资源一起复制到 `<App.app>/app/mjpilot_embed_runtime.py`（macOS 主机为
  `<resources>/app/mjpilot_embed_runtime.py`），由 `mjpilot_embed_init()` 导入。

C 侧有两种调用方式：
* 类型化包装（推荐 UI 直接用）：`mjpilot_embed_selftest / create_table / act / ...`
  → 直接调用本模块同名函数，返回原始 JSON 字符串；异常由 C 捕获并写入 last_error。
* 通用 JSON 分发：`mjpilot_embed_call(method, args_json)` → 调用 `dispatch()`，
  永远返回一个 JSON 信封：
    {"ok": true,  "result": <已解码的 state 对象 / selftest 对象 / save_session 原始字符串 / ...>}
    {"ok": false, "error": "Type: message", "traceback": "..."}
"""
from __future__ import annotations

import json
import sys
import traceback

__all__ = [
    'version', 'info', 'selftest', 'create_table', 'new_session', 'act',
    'auto_step', 'ai_step', 'next_round', 'state', 'save_session', 'load_session',
    'online_connect', 'online_create', 'online_join', 'online_ready',
    'online_start', 'online_rooms', 'online_leave', 'online_again',
    'online_close', 'online_act', 'online_state',
    'dispatch',
]


def _bridge():
    from mjpilot import bridge
    return bridge


def version() -> str:
    """mjpilot 核心版本（mjpilot.__version__）。"""
    return _bridge().version()


def info() -> dict:
    """运行时自检信息；不涉及任何对局数据。"""
    import os
    import tempfile
    from mjpilot import __version__
    exts = sorted(
        name for name, mod in list(sys.modules.items())
        if (getattr(mod, '__file__', None) or '').endswith(('.so', '.fwork'))
    )
    return {
        'mjpilot_version': __version__,
        'python_version': sys.version.split()[0],
        'python_implementation': sys.implementation.name,
        'executable': sys.executable,
        'prefix': sys.prefix,
        'filesystem_encoding': sys.getfilesystemencoding(),
        'utf8_mode': bool(sys.flags.utf8_mode),
        'tmpdir': tempfile.gettempdir(),
        'path': list(sys.path),
        'extension_modules': exts,
    }


def selftest(vectors_dir=None) -> str:
    """运行 53 条契约向量 + bridge_smoke；返回 selftest 摘要的 JSON 字符串。"""
    from mjpilot import contract
    # 空字符串按“未指定”处理：contract.selftest(None) 会优先用包内 mjpilot/vectors。
    return json.dumps(contract.selftest(vectors_dir or None), ensure_ascii=False, separators=(',', ':'))


def create_table(data_dir, level='normal', seed=-1, exchange_three=False,
                 allow_pinghu=False) -> str:
    """新建一桌；返回 mobile-view/v1 状态 JSON 字符串。seed<0 表示随机。"""
    return _bridge().create_table(
        data_dir, level=level, seed=int(seed), exchange_three=bool(exchange_three),
        allow_pinghu=bool(allow_pinghu))


def new_session(data_dir, level='normal', exchange_three=False,
                allow_pinghu=False) -> str:
    """回大厅后重开一桌（重新抽对手、清累计分）。"""
    return _bridge().new_session(data_dir, level=level,
                                 exchange_three=bool(exchange_three),
                                 allow_pinghu=bool(allow_pinghu))


def act(kind, tile=-1, suit=-1, tiles='') -> str:
    """人类动作；参数校验完全由 mjpilot.bridge 负责，非法动作抛 ValueError。"""
    return _bridge().act(kind, tile=int(tile), suit=int(suit), tiles=tiles)


def auto_step() -> str:
    """托管一步（当前轮到人类时由内部代理代打），返回状态 JSON 字符串。"""
    return _bridge().auto_step()


def ai_step() -> str:
    """人类已胡后逐张推进电脑，返回状态 JSON 字符串。"""
    return _bridge().ai_step()


def next_round() -> str:
    """结算后开下一局，返回状态 JSON 字符串。"""
    return _bridge().next_round()


def state() -> str:
    """当前状态 JSON 字符串。"""
    return _bridge().state()


def save_session() -> str:
    """受信存档（含隐藏手牌/AI RNG）的 JSON 字符串；只可写 App 沙盒，不得打印或暴露给 UI。"""
    return _bridge().save_session()


def load_session(raw) -> str:
    """从 save_session() 的字符串恢复会话，返回恢复后的状态 JSON 字符串。"""
    return _bridge().load_session(raw)


# ------------------------------------------------------------------ 联网对战
_ONLINE_ACTIONS = {
    'connect', 'create', 'join', 'ready', 'start', 'rooms', 'leave',
    'again', 'close', 'act', 'state',
}


def _online_dispatch(action: str, args: list):
    """转发到 mjpilot.android_online（与 Android 共用同一套协议与状态适配）。"""
    if action not in _ONLINE_ACTIONS:
        raise ValueError(f'未知联网方法: {action!r}')
    if not isinstance(args, list):
        raise TypeError('联网方法参数必须是数组')
    from mjpilot import android_online
    result = getattr(android_online, action)(*args)
    if isinstance(result, str):
        return json.loads(result)
    return result


# ------------------------------------------------------------------ 通用 JSON 分发
_STATE_METHODS = ('create_table', 'new_session', 'act', 'auto_step', 'ai_step',
                  'next_round', 'state', 'load_session')


def _dispatch(method: str, args: dict):
    if method == 'version':
        return version()
    if method == 'info':
        return info()
    if method == 'selftest':
        # selftest 返回值本身已是 JSON 字符串，解一层后作为 result 对象返回。
        return json.loads(selftest(args.get('vectors_dir')))
    if method == 'create_table':
        return create_table(args['data_dir'], args.get('level', 'normal'),
                            args.get('seed', -1), args.get('exchange_three', False),
                            args.get('allow_pinghu', False))
    if method == 'new_session':
        return new_session(args['data_dir'], args.get('level', 'normal'),
                           args.get('exchange_three', False),
                           args.get('allow_pinghu', False))
    if method == 'act':
        return act(args['kind'], args.get('tile', -1), args.get('suit', -1),
                   args.get('tiles', ''))
    if method in ('auto_step', 'ai_step', 'next_round', 'state'):
        return getattr(_bridge(), method)()
    if method == 'save_session':
        # 保持为原始字符串：调用方应原样写入沙盒文件，不要当普通状态 JSON 解析展示。
        return save_session()
    if method == 'load_session':
        raw = args.get('raw')
        if not isinstance(raw, str):
            raise TypeError('load_session 需要字符串参数 raw')
        return load_session(raw)
    if isinstance(method, str) and method.startswith('online_'):
        return _online_dispatch(method[len('online_'):], args.get('args', []))
    raise ValueError(f'未知方法: {method!r}')


def dispatch(method: str, args_json=None) -> str:
    """通用入口；永远返回 JSON 信封字符串（不向 C 抛异常）。"""
    try:
        if args_json:
            args = json.loads(args_json)
        else:
            args = {}
        if not isinstance(args, dict):
            raise TypeError('args_json 必须是 JSON 对象')
        result = _dispatch(str(method), args)
        # 对局类方法返回的是 bridge 的状态 JSON 字符串；解一层让 Swift 直接拿到对象。
        if method in _STATE_METHODS:
            if not isinstance(result, str):
                raise TypeError(f'{method} 应返回 JSON 字符串')
            result = json.loads(result)
        return json.dumps({'ok': True, 'result': result}, ensure_ascii=False, separators=(',', ':'))
    except Exception as exc:  # noqa: BLE001 — 统一转成错误信封交给 Swift
        return json.dumps({
            'ok': False,
            'error': f'{type(exc).__name__}: {exc}',
            'traceback': traceback.format_exc(),
        }, ensure_ascii=False, separators=(',', ':'))
