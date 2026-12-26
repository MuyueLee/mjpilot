"""联网帧编解码（NDJSON 一行一帧）。

口径：design/03-协议与联网.md §2、design/11-模块接口.md `net.proto`。

- 一帧一行：`json.dumps(...) + b'\\n'`，UTF-8，不做 ASCII 转义，抓包可读。
- 上行 `act / resume / ping`（`hello` 为 §4 房间流程的握手扩展）；
  下行 `evt / snap / ack / err / pong`。
- 单帧上限 ``MAX_FRAME = 8192`` 字节（正文，不含换行）。
- ``valid`` 只做"上行 + seq 严格递增 + 必要字段"的语义校验，语法解析在 ``decode``。
"""

from __future__ import annotations

import json
import math
from typing import Any

from ..core.errors import Err

MAX_FRAME = 8192
"""单帧上限（字节，不含结尾换行）。超限连接应断开。"""

#: 上行帧类型。`hello` 不属于 §2 三种，但 §4 的 `connect → hello(nick)` 需要它。
UPLINK = frozenset({'act', 'resume', 'ping', 'hello'})
#: 下行帧类型。
DOWNLINK = frozenset({'evt', 'snap', 'ack', 'err', 'pong', 'auth'})
ALL_KINDS = UPLINK | DOWNLINK

E_BAD_FRAME = 'E_BAD_FRAME'
E_TOO_LONG = 'E_TOO_LONG'
E_BAD_SEQ = 'E_BAD_SEQ'

#: `err` 帧的 code → 默认中文消息，前端直接显示。
CODES: dict[str, str] = {
    E_BAD_FRAME: '帧格式非法',
    E_TOO_LONG: f'单帧上限 {MAX_FRAME} 字节',
    E_BAD_SEQ: 'seq 必须单调递增',
    'E_BAD_ACTION': '非法动作',
    'E_NOT_YOUR_TURN': '还没轮到你',
    'E_BAD_GAME': '对局号不匹配',
    'E_AUTH': '应用认证失败或尚未完成',
    'E_NO_ROOM': '房间不存在',
    'E_ROOM_FULL': '房间已满 4 人',
    'E_SERVER_FULL': '服务器满房，已排队',
    'E_BAD_STATE': '当前状态不允许该操作',
    'E_NOT_OWNER': '只有房主可以操作',
    'E_TOKEN_INVALID': '重连 token 无效或已过期',
    'E_NO_CORE': '缺少 core.state.Game',
    'E_OFFLINE': '连接已断开',
    'E_RECONNECT': '重连失败',
    'E_INTERNAL': '服务端内部错误',
}


def msg_for(code: str) -> str:
    """code → 默认中文消息；未知 code 原样返回。"""
    return CODES.get(code, code)


def _is_int(x: Any) -> bool:
    """真正的 int（排除 bool）。"""
    return isinstance(x, int) and not isinstance(x, bool)


def _reject_constant(name: str):
    """拒绝 NaN / Infinity：JSON 扩展字面量不属于帧格式。"""
    raise ValueError(f'不允许的 JSON 常量: {name}')


def _no_duplicate_keys(pairs):
    """拒绝重复字段：帧要可审计，重复键只会让两端理解不一致。"""
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError(f'重复字段: {key}')
        obj[key] = val
    return obj


def encode(frame: dict) -> bytes:
    """帧 -> 一行 UTF-8 字节（含结尾 ``\\n``）。

    非法帧（非 dict、未知 ``t``、含 NaN、超长）抛 ``Err``。
    """
    if not isinstance(frame, dict):
        raise Err(E_BAD_FRAME, '帧必须是对象')
    kind = frame.get('t')
    if not isinstance(kind, str) or kind not in ALL_KINDS:
        raise Err(E_BAD_FRAME, f'未知帧类型: {kind!r}')
    try:
        text = json.dumps(frame, ensure_ascii=False, separators=(',', ':'),
                          allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise Err(E_BAD_FRAME, f'帧不可序列化: {exc}') from None
    try:
        data = text.encode('utf-8')
    except UnicodeEncodeError:
        raise Err(E_BAD_FRAME, '帧不是合法 UTF-8') from None
    if len(data) > MAX_FRAME:
        raise Err(E_TOO_LONG, f'单帧上限 {MAX_FRAME} 字节，实际 {len(data)}')
    return data + b'\n'


def decode(line: bytes | str) -> dict:
    """一行字节/字符串 -> 帧 dict。非法一律抛 ``Err('E_BAD_FRAME')``。

    接受 ``\\n`` / ``\\r\\n`` 结尾；一帧内不允许再出现换行。
    """
    if isinstance(line, (bytes, bytearray, memoryview)):
        raw = bytes(line)
    elif isinstance(line, str):
        try:
            raw = line.encode('utf-8')
        except UnicodeEncodeError:
            raise Err(E_BAD_FRAME, '帧不是合法 UTF-8') from None
    else:
        raise Err(E_BAD_FRAME, f'行类型非法: {type(line).__name__}')

    if raw.endswith(b'\r\n'):
        raw = raw[:-2]
    elif raw.endswith(b'\n'):
        raw = raw[:-1]
    if len(raw) > MAX_FRAME:
        raise Err(E_BAD_FRAME, f'帧超长: {len(raw)} > {MAX_FRAME}')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise Err(E_BAD_FRAME, '帧不是合法 UTF-8') from None
    if '\n' in text or '\r' in text:
        raise Err(E_BAD_FRAME, '一帧一行，帧内不得含换行')
    try:
        frame = json.loads(text, object_pairs_hook=_no_duplicate_keys,
                           parse_constant=_reject_constant)
    except (ValueError, TypeError) as exc:
        raise Err(E_BAD_FRAME, f'JSON 解析失败: {exc}') from None

    if not isinstance(frame, dict):
        raise Err(E_BAD_FRAME, '帧必须是对象')
    kind = frame.get('t')
    if not isinstance(kind, str) or kind not in ALL_KINDS:
        raise Err(E_BAD_FRAME, f'未知帧类型: {kind!r}')
    payload = frame.get('p')
    if payload is None:
        frame['p'] = payload = {}
    if not isinstance(payload, dict):
        raise Err(E_BAD_FRAME, 'p 必须是对象')
    if 'seq' in frame and not (_is_int(frame['seq']) and frame['seq'] >= 0):
        raise Err(E_BAD_FRAME, f'seq 非法: {frame["seq"]!r}')
    return frame


def valid(frame: dict, last_seq: int) -> bool:
    """上行帧是否合法：``seq`` 严格大于 ``last_seq``，且载荷字段齐全。

    ``last_seq`` 为 0 表示本连接还没收到过合法上行帧。
    """
    if not isinstance(frame, dict):
        return False
    kind = frame.get('t')
    if kind not in UPLINK:
        return False
    seq = frame.get('seq')
    if not _is_int(seq) or seq < 0:
        return False
    if last_seq is None:
        last_seq = 0
    if not _is_int(last_seq):
        return False
    if seq <= last_seq:
        return False
    payload = frame.get('p')
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return False
    if kind == 'act':
        action = payload.get('kind')
        if not isinstance(action, str) or not action.strip():
            return False
    elif kind == 'resume':
        token = payload.get('token')
        if not isinstance(token, str) or not token:
            return False
    elif kind == 'hello':
        nick = payload.get('nick')
        if not isinstance(nick, str) or not nick.strip():
            return False
    elif kind == 'ping':
        ts = payload.get('ts')
        if ts is not None and (isinstance(ts, bool)
                               or not isinstance(ts, (int, float))
                               or not math.isfinite(ts)):
            return False
    return True


def make(t: str, seq: int | None = None, **payload) -> dict:
    """便捷组帧：``make('act', 3, kind='discard', tile=13)``。"""
    frame: dict = {'seq': seq, 't': t} if seq is not None else {'t': t}
    frame['p'] = dict(payload)
    return frame
