"""store — 持久层（sqlite）：对局、事件、战绩、导出与保留期清理。

对外入口集中在 `mjpilot.store.db`，这里做扁平再导出：

    from mjpilot.store import db
    from mjpilot.store import save_game, load_game, stats
"""

from .db import (
    DB_PATH,
    RETENTION_DAYS,
    SCHEMA_VERSION,
    NickTaken,
    append_event,
    close,
    current_path,
    db_path,
    export_jsonl,
    get_player,
    init_db,
    load_game,
    prune,
    save_game,
    save_player,
    stats,
)

__all__ = [
    'DB_PATH',
    'RETENTION_DAYS',
    'SCHEMA_VERSION',
    'NickTaken',
    'db_path',
    'init_db',
    'close',
    'current_path',
    'save_game',
    'append_event',
    'load_game',
    'save_player',
    'get_player',
    'stats',
    'export_jsonl',
    'prune',
]
