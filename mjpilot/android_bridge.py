"""Android 兼容壳：实现已迁到 mjpilot.bridge。

历史 Android 构建通过 `mjpilot.android_bridge` 调用；本文件保持旧导入路径可用。
新平台请直接使用 `mjpilot.bridge.session`，不要依赖 Android 专用名称。
"""
from .bridge.debug_preview import debug_preview
from .bridge.session import (
    CONTRACT_VERSION,
    MobileSession,
    Table,
    _last_discard_from_rows,
    act,
    ai_step,
    auto_step,
    create_table,
    new_session,
    next_round,
    load_session,
    save_session,
    state,
    version,
)

def selftest(vectors_dir=None) -> str:
    """debug 自检：在 Android 内运行契约向量，返回 JSON 摘要。"""
    import json
    from .contract import selftest as _selftest
    return json.dumps(_selftest(vectors_dir), ensure_ascii=False, separators=(',', ':'))


__all__ = [
    'CONTRACT_VERSION', 'MobileSession', 'Table', '_last_discard_from_rows',
    'create_table', 'act', 'auto_step', 'ai_step', 'next_round', 'state',
    'new_session', 'save_session', 'load_session', 'version', 'debug_preview', 'selftest',
]
