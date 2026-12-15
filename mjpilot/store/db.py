"""store.db — sqlite 持久层：对局、事件、战绩、JSONL 导出与保留期清理。

依据：
- design/14-数据与隐私.md：player / game / event / delta 四张表，保留 1 个月，导出 JSONL。
- design/11-模块接口.md 的 store.db 段：save_game / load_game / stats。

不变量：
- 事件是权威。event 以 (game_id, seq) 为主键，快照与战绩都能从事件重建；
  重存同一局是幂等的（按 seq upsert，不产生重复行）。
- 昵称唯一。player.nick 带 UNIQUE 约束，冲突抛 NickTaken（sqlite3.IntegrityError
  的子类，`except sqlite3.IntegrityError` 同样接得住）。
- 短事务 + 单连接。进程内一把 RLock 串行化写入，每次写用一条 BEGIN IMMEDIATE
  短事务；连接开 check_same_thread=False 并启用 WAL，多线程顺序写不会锁死。
- 删局即级联。event / delta 通过外键 ON DELETE CASCADE 跟随 game 删除。
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import os
import sqlite3
import threading
import time
import uuid
from typing import Any, Iterator

__all__ = [
    'DB_PATH',
    'RETENTION_DAYS',
    'SCHEMA_VERSION',
    'NickTaken',
    'db_path',
    'init_db',
    'current_path',
    'close',
    'save_game',
    'append_event',
    'load_game',
    'save_player',
    'get_player',
    'stats',
    'export_jsonl',
    'prune',
]

#: 保留期（天）。设计口径：事件保留 1 个月。
RETENTION_DAYS = 30

#: 表结构版本，写入 PRAGMA user_version。
SCHEMA_VERSION = 1

#: 默认库路径：<cwd>/mjpilot.db，可用环境变量 MJPILOT_DB 覆盖。
DB_PATH = os.environ.get('MJPILOT_DB') or os.path.join(os.getcwd(), 'mjpilot.db')

GAME_FIELDS = ('game_id', 'seed', 'rules_ver', 'started_at', 'ended_at', 'reason')

#: meta 里的宽松别名，方便内核/CLI 直接甩过来。
_META_ALIASES = {
    'id': 'game_id',
    'rules_version': 'rules_ver',
    'rules': 'rules_ver',
    'start': 'started_at',
    'started': 'started_at',
    'start_time': 'started_at',
    'begin_at': 'started_at',
    'end': 'ended_at',
    'ended': 'ended_at',
    'end_time': 'ended_at',
    'finish_at': 'ended_at',
    'end_reason': 'reason',
    'over_reason': 'reason',
    'result': 'reason',
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS player(
    uid        TEXT PRIMARY KEY,
    nick       TEXT UNIQUE,
    created_at INT,
    stats_json TEXT
);
CREATE TABLE IF NOT EXISTS game(
    game_id    TEXT PRIMARY KEY,
    seed       INT,
    rules_ver  TEXT,
    started_at INT,
    ended_at   INT,
    reason     TEXT
);
CREATE TABLE IF NOT EXISTS event(
    game_id TEXT NOT NULL,
    seq     INT  NOT NULL,
    t       INT,
    seat    INT,
    frame   TEXT,
    PRIMARY KEY(game_id, seq),
    FOREIGN KEY(game_id) REFERENCES game(game_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS delta(
    game_id TEXT NOT NULL,
    seat    INT,
    delta   INT,
    FOREIGN KEY(game_id) REFERENCES game(game_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_event_game   ON event(game_id, seq);
CREATE INDEX IF NOT EXISTS idx_delta_game   ON delta(game_id, seat);
CREATE INDEX IF NOT EXISTS idx_game_started ON game(started_at);
CREATE INDEX IF NOT EXISTS idx_game_ended   ON game(ended_at);
"""


class NickTaken(sqlite3.IntegrityError):
    """昵称已被其他 uid 占用。兼作 sqlite3.IntegrityError，便于调用方兜底。"""

    def __init__(self, nick: Any, uid: Any = None) -> None:
        super().__init__('nick already taken: %r (uid=%r)' % (nick, uid))
        self.nick = nick
        self.uid = uid


# ---------------------------------------------------------------- 连接与建库

_DB_LOCK = threading.RLock()
_DEFAULT_CONN: sqlite3.Connection | None = None
_DEFAULT_PATH: str | None = None


def db_path(path: str | os.PathLike[str] | None = None) -> str:
    """解析库路径：显式 path > 环境变量 MJPILOT_DB > 模块常量 DB_PATH。"""
    if path is not None:
        raw = os.fspath(path)
    else:
        raw = os.environ.get('MJPILOT_DB') or DB_PATH
    if raw == ':memory:' or raw.startswith('file:'):
        return raw
    return os.path.abspath(os.path.expanduser(raw))


def _configure(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=NORMAL')
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=5000')
    conn.execute('PRAGMA temp_store=MEMORY')


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.execute('PRAGMA user_version=%d' % SCHEMA_VERSION)


def init_db(path: str | os.PathLike[str] | None = None) -> sqlite3.Connection:
    """建库（幂等）并返回进程内默认连接。

    - 同一个 path 重复调用返回同一个连接，不重建表、不清数据。
    - path 变化时关闭旧连接、切换到新库。
    - path 缺省时沿用已建立的默认连接（粘性）；首次调用才按
      MJPILOT_DB / DB_PATH 解析。想换库先 `close()` 或显式传 path。
    - 开启 WAL + 外键 + 5s busy_timeout，连接可跨线程使用（写由 RLock 串行化）。
    """
    with _DB_LOCK:
        global _DEFAULT_CONN, _DEFAULT_PATH
        if _DEFAULT_CONN is not None and path is None:
            return _DEFAULT_CONN
        resolved = db_path(path)
        if _DEFAULT_CONN is not None and _DEFAULT_PATH == resolved:
            return _DEFAULT_CONN
        if _DEFAULT_CONN is not None:
            try:
                _DEFAULT_CONN.close()
            except sqlite3.Error:
                pass
            _DEFAULT_CONN = None
            _DEFAULT_PATH = None
        if resolved != ':memory:' and not resolved.startswith('file:'):
            parent = os.path.dirname(resolved)
            if parent:
                os.makedirs(parent, exist_ok=True)
        conn = sqlite3.connect(
            resolved,
            timeout=5.0,
            isolation_level=None,          # 手写 BEGIN/COMMIT，事务边界自己控
            check_same_thread=False,       # 多线程经 RLock 串行写
        )
        _configure(conn)
        _create_schema(conn)
        _DEFAULT_CONN = conn
        _DEFAULT_PATH = resolved
        return conn


def current_path() -> str | None:
    """当前默认连接指向的库路径；尚未建连时为 None。"""
    return _DEFAULT_PATH


def close() -> None:
    """关闭默认连接（测试与退出时用）。下次调用会自动重新打开。"""
    with _DB_LOCK:
        global _DEFAULT_CONN, _DEFAULT_PATH
        if _DEFAULT_CONN is not None:
            try:
                _DEFAULT_CONN.close()
            except sqlite3.Error:
                pass
        _DEFAULT_CONN = None
        _DEFAULT_PATH = None


@contextlib.contextmanager
def _write() -> Iterator[sqlite3.Connection]:
    """短写事务：BEGIN IMMEDIATE … COMMIT，异常回滚。锁内取连接，防止被换库。"""
    with _DB_LOCK:
        conn = init_db()
        conn.execute('BEGIN IMMEDIATE')
        try:
            yield conn
        except BaseException:
            try:
                conn.execute('ROLLBACK')
            except sqlite3.Error:
                pass
            raise
        else:
            conn.execute('COMMIT')


@contextlib.contextmanager
def _read() -> Iterator[sqlite3.Connection]:
    with _DB_LOCK:
        yield init_db()


# ---------------------------------------------------------------- 序列化工具

def _json_default(obj: Any) -> Any:
    if isinstance(obj, (set, frozenset)):
        return sorted(obj, key=str)
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode('utf-8', 'replace')
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)
    as_dict = getattr(obj, 'as_dict', None)
    if callable(as_dict):
        return as_dict()
    return str(obj)


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=_json_default)


def _loads(text: str | None) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None if value is None else int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return int(float(text))
        except ValueError:
            return None
    return None


def _norm_meta(meta: dict | None) -> dict:
    """把调用方的 meta 归一到 game 表字段（game_id/seed/rules_ver/…）。"""
    raw = dict(meta or {})
    for alias, field in _META_ALIASES.items():
        if alias in raw and field not in raw:
            raw[field] = raw[alias]
    out: dict[str, Any] = {}
    gid = raw.get('game_id')
    out['game_id'] = str(gid) if gid not in (None, '') else 'g' + uuid.uuid4().hex[:15]
    seed = raw.get('seed')
    seed_int = _as_int(seed)
    out['seed'] = seed_int if seed_int is not None else seed
    rules_ver = raw.get('rules_ver')
    out['rules_ver'] = None if rules_ver is None else str(rules_ver)
    out['started_at'] = _as_int(raw.get('started_at'))
    out['ended_at'] = _as_int(raw.get('ended_at'))
    reason = raw.get('reason')
    out['reason'] = None if reason is None else str(reason)
    return out


def _last_reason(events: list) -> str | None:
    for ev in reversed(events):
        if not isinstance(ev, dict):
            continue
        kind = ev.get('kind') or ev.get('type') or ev.get('event') or ev.get('name')
        if kind == 'gameover':
            reason = ev.get('reason') or ev.get('why') or ev.get('msg')
            return None if reason is None else str(reason)
    return None


def _event_row(ev: dict, index: int) -> tuple[int, int | None, int | None, str]:
    """事件 -> (seq, t, seat, frame)。seq 缺省按列表下标补，frame 存整条 JSON。"""
    if not isinstance(ev, dict):
        raise TypeError('event 必须是 dict，收到 %r' % (type(ev).__name__,))
    seq = _as_int(ev.get('seq'))
    if seq is None:
        seq = index + 1
    if seq < 1:
        raise ValueError('event seq 必须 >= 1，收到 %r' % (seq,))
    t = _as_int(ev.get('t'))
    if t is None:
        t = _as_int(ev.get('ts'))
    if t is None:
        t = _as_int(ev.get('timestamp'))
    seat = _as_int(ev.get('seat'))
    return seq, t, seat, _dumps(ev)


def _delta_pairs(raw: Any) -> list[tuple[int, int]]:
    """容忍 {seat: d}、[{seat,delta}]、[d0,d1,…]、[(seat,d)] 几种写法。"""
    pairs: list[tuple[int, int]] = []
    if isinstance(raw, dict):
        for seat, value in raw.items():
            s, d = _as_int(seat), _as_int(value)
            if s is not None and d is not None:
                pairs.append((s, d))
    elif isinstance(raw, (list, tuple)):
        for index, item in enumerate(raw):
            if isinstance(item, dict):
                s = _as_int(item.get('seat', index))
                d = _as_int(item.get('delta', item.get('d', item.get('score'))))
                if s is not None and d is not None:
                    pairs.append((s, d))
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                s, d = _as_int(item[0]), _as_int(item[1])
                if s is not None and d is not None:
                    pairs.append((s, d))
            else:
                d = _as_int(item)
                if d is not None:
                    pairs.append((index, d))
    return pairs


def _collect_deltas(meta: dict, events: list) -> list[tuple[int, int]]:
    """结算分：优先 meta.delta/deltas/settle，其次 settle 事件里的 delta。"""
    rows = _delta_pairs(meta.get('delta', meta.get('deltas', meta.get('settle'))))
    if rows:
        return rows
    for ev in events:
        if not isinstance(ev, dict):
            continue
        kind = ev.get('kind') or ev.get('type') or ev.get('event') or ev.get('name')
        if kind in ('settle', 'gameover'):
            rows = _delta_pairs(ev.get('delta', ev.get('deltas', ev.get('settle'))))
            if rows:
                return rows
    return []


def _row_to_event(row: sqlite3.Row) -> dict:
    payload = _loads(row['frame'])
    ev = dict(payload) if isinstance(payload, dict) else {'frame': payload}
    ev['seq'] = row['seq']            # 列是权威，防止 frame 里的 seq 漂移
    if row['t'] is not None:
        ev['t'] = row['t']
    if row['seat'] is not None:
        ev['seat'] = row['seat']
    return ev


def _default_stats() -> dict:
    return {
        'games': 0,
        'wins': 0,
        'win_rate': 0.0,
        'fan': {},
        'total_delta': 0,
    }


# ---------------------------------------------------------------- 对局与事件

def save_game(meta: dict, events: list[dict]) -> str:
    """整局落库（幂等）：写 game 行、按 seq upsert 事件、重建 delta。返回 game_id。

    meta 认 game_id / seed / rules_ver / started_at / ended_at / reason，
    也接受 id、rules_version、start、end、end_reason 等别名；缺 reason 时
    取最后一条 gameover 事件的 reason。delta 取 meta['delta'] 或 settle 事件。
    """
    events = list(events or [])
    normalized = _norm_meta(meta)
    gid = normalized['game_id']
    if not normalized['reason']:
        normalized['reason'] = _last_reason(events)
    if normalized['ended_at'] is None and normalized['reason'] is not None:
        normalized['ended_at'] = int(time.time())
    rows = [_event_row(ev, i) for i, ev in enumerate(events)]
    deltas = _collect_deltas(dict(meta or {}), events)

    with _write() as conn:
        conn.execute(
            'INSERT INTO game(game_id, seed, rules_ver, started_at, ended_at, reason) '
            'VALUES(:game_id, :seed, :rules_ver, :started_at, :ended_at, :reason) '
            'ON CONFLICT(game_id) DO UPDATE SET '
            'seed=excluded.seed, rules_ver=excluded.rules_ver, '
            'started_at=excluded.started_at, ended_at=excluded.ended_at, reason=excluded.reason',
            normalized,
        )
        conn.executemany(
            'INSERT INTO event(game_id, seq, t, seat, frame) VALUES(?, ?, ?, ?, ?) '
            'ON CONFLICT(game_id, seq) DO UPDATE SET '
            't=excluded.t, seat=excluded.seat, frame=excluded.frame',
            [(gid, seq, t, seat, frame) for seq, t, seat, frame in rows],
        )
        conn.execute('DELETE FROM delta WHERE game_id=?', (gid,))
        if deltas:
            conn.executemany(
                'INSERT INTO delta(game_id, seat, delta) VALUES(?, ?, ?)',
                [(gid, seat, d) for seat, d in deltas],
            )
    return gid


def append_event(game_id: str, seq: int, ev: dict) -> None:
    """追加/覆盖一条事件。game 行不存在时自动补一条占位行（外键先落地）。"""
    gid = str(game_id)
    seq = _as_int(seq)
    if seq is None or seq < 1:
        raise ValueError('seq 必须 >= 1，收到 %r' % (seq,))
    _, t, seat, frame = _event_row(dict(ev or {}, seq=seq), seq - 1)
    with _write() as conn:
        conn.execute(
            'INSERT OR IGNORE INTO game(game_id, started_at) VALUES(?, ?)',
            (gid, int(time.time())),
        )
        conn.execute(
            'INSERT INTO event(game_id, seq, t, seat, frame) VALUES(?, ?, ?, ?, ?) '
            'ON CONFLICT(game_id, seq) DO UPDATE SET '
            't=excluded.t, seat=excluded.seat, frame=excluded.frame',
            (gid, seq, t, seat, frame),
        )


def load_game(game_id: str) -> tuple[dict, list[dict]]:
    """读回一局：(meta, events)。meta 含 delta 列表，events 按 seq 升序。

    game 不存在抛 KeyError——静默返回空局会把调用方的 bug 藏起来。
    """
    gid = str(game_id)
    with _read() as conn:
        row = conn.execute(
            'SELECT game_id, seed, rules_ver, started_at, ended_at, reason '
            'FROM game WHERE game_id=?',
            (gid,),
        ).fetchone()
        if row is None:
            raise KeyError('game not found: %s' % gid)
        meta = {key: row[key] for key in GAME_FIELDS}
        meta['delta'] = [
            {'seat': r['seat'], 'delta': r['delta']}
            for r in conn.execute(
                'SELECT seat, delta FROM delta WHERE game_id=? ORDER BY seat', (gid,)
            )
        ]
        events = [
            _row_to_event(r)
            for r in conn.execute(
                'SELECT seq, t, seat, frame FROM event WHERE game_id=? ORDER BY seq', (gid,)
            )
        ]
    return meta, events


# ---------------------------------------------------------------- 玩家与战绩

def recent_games(limit: int = 20) -> list[dict]:
    """最近的对局摘要，供 `mjpilot replay` 列出可回放编号。"""
    limit = max(1, int(limit))
    with _read() as conn:
        rows = conn.execute(
            'SELECT game_id, seed, started_at, ended_at, reason FROM game '
            'ORDER BY COALESCE(started_at, 0) DESC, game_id DESC LIMIT ?',
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def save_player(uid: str, nick: str, stats: dict) -> None:
    """写入/更新玩家。昵称冲突抛 NickTaken（sqlite3.IntegrityError 子类）。

    stats 与已有 stats_json 合并（键覆盖），便于逐局累加局数/胜场/番分布；
    created_at 只在首次插入时写。
    """
    uid = str(uid)
    if not uid.strip():
        raise ValueError('uid 不能为空')
    if nick is None:
        raise ValueError('nick 不能为空')
    nick = str(nick).strip()
    if not nick:
        raise ValueError('nick 不能为空')
    if not isinstance(stats, dict):
        raise TypeError('stats 必须是 dict，收到 %r' % (type(stats).__name__,))

    with _write() as conn:
        row = conn.execute(
            'SELECT stats_json FROM player WHERE uid=?', (uid,)
        ).fetchone()
        merged: dict[str, Any] = {}
        if row is not None:
            old = _loads(row['stats_json'])
            if isinstance(old, dict):
                merged.update(old)
        merged.update(stats)
        owner = conn.execute(
            'SELECT uid FROM player WHERE nick=?', (nick,)
        ).fetchone()
        if owner is not None and owner['uid'] != uid:
            raise NickTaken(nick, uid)
        if row is None:
            try:
                conn.execute(
                    'INSERT INTO player(uid, nick, created_at, stats_json) VALUES(?, ?, ?, ?)',
                    (uid, nick, int(time.time()), _dumps(merged)),
                )
            except sqlite3.IntegrityError as exc:
                raise NickTaken(nick, uid) from exc
        else:
            try:
                conn.execute(
                    'UPDATE player SET nick=?, stats_json=? WHERE uid=?',
                    (nick, _dumps(merged), uid),
                )
            except sqlite3.IntegrityError as exc:
                raise NickTaken(nick, uid) from exc


def get_player(uid: str) -> dict | None:
    """单个玩家原始档案；不存在返回 None。stats 为落库的 stats_json。"""
    with _read() as conn:
        row = conn.execute(
            'SELECT uid, nick, created_at, stats_json FROM player WHERE uid=?',
            (str(uid),),
        ).fetchone()
    if row is None:
        return None
    data = _loads(row['stats_json'])
    return {
        'uid': row['uid'],
        'nick': row['nick'],
        'created_at': row['created_at'],
        'stats': data if isinstance(data, dict) else {},
    }


def stats(uid: str) -> dict:
    """聚合战绩：局数 / 胜场 / 胜率 / 番分布 / 累计分。未知 uid 返回全零骨架。

    只存聚合，不落手牌快照（design/14 §2）。
    """
    uid = str(uid)
    base = _default_stats()
    with _read() as conn:
        row = conn.execute(
            'SELECT uid, nick, created_at, stats_json FROM player WHERE uid=?',
            (uid,),
        ).fetchone()
    if row is None:
        out: dict[str, Any] = {'uid': uid, 'nick': None, 'created_at': None}
        out.update(base)
        return out
    data = _loads(row['stats_json'])
    merged = dict(base)
    if isinstance(data, dict):
        merged.update(data)
    games = _as_int(merged.get('games')) or 0
    wins = _as_int(merged.get('wins')) or 0
    merged['games'] = games
    merged['wins'] = wins
    if not isinstance(data, dict) or 'win_rate' not in data:
        merged['win_rate'] = round(wins / games, 4) if games else 0.0
    if not isinstance(merged.get('fan'), dict):
        merged['fan'] = {}
    if _as_int(merged.get('total_delta')) is None:
        merged['total_delta'] = 0
    out = {'uid': row['uid'], 'nick': row['nick'], 'created_at': row['created_at']}
    out.update(merged)
    return out


# ---------------------------------------------------------------- 导出与清理

def export_jsonl(game_id: str, path: str) -> int:
    """导出回放为 JSONL，返回写出的行数。

    第一行 `{"record": "game", …}` 是该局 meta（含 delta），其后每行一条事件
    `{"record": "event", "seq": …, …}`，按 seq 升序。先写临时文件再 os.replace，
    不会留下半个导出文件。
    """
    meta, events = load_game(game_id)
    lines: list[str] = [_dumps({**meta, 'record': 'game'})]
    for ev in events:
        item = dict(ev)
        item['record'] = 'event'          # 事件自带的同名字段不许覆盖封装字段
        item['game_id'] = meta['game_id']
        lines.append(_dumps(item))
    target = os.path.abspath(os.path.expanduser(str(path)))
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = target + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
        for line in lines:
            fh.write(line + '\n')
    os.replace(tmp, target)
    return len(lines)


def prune(days: int = RETENTION_DAYS) -> int:
    """删除超期对局（ended_at，缺失时回退 started_at），返回删除的局数。

    级联删掉 event / delta。两端时间戳都为空的对局无法判定，保留不删。
    """
    days = RETENTION_DAYS if days is None else _as_int(days)
    if days is None or days < 0:
        raise ValueError('days 必须是非负整数，收到 %r' % (days,))
    cutoff = int(time.time()) - days * 86400
    with _write() as conn:
        cur = conn.execute(
            'DELETE FROM game WHERE COALESCE(ended_at, started_at) IS NOT NULL '
            'AND COALESCE(ended_at, started_at) < ?',
            (cutoff,),
        )
        return max(0, cur.rowcount or 0)
