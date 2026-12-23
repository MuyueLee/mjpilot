"""移动端共享 bridge：平台只依赖这里的 JSON 契约。"""
from .session import (
    CONTRACT_VERSION,
    MobileSession,
    Table,
    act,
    ai_step,
    auto_step,
    create_table,
    new_session,
    next_round,
    save_session,
    load_session,
    state,
    version,
)

__all__ = [
    'CONTRACT_VERSION', 'MobileSession', 'Table',
    'create_table', 'act', 'auto_step', 'ai_step', 'next_round', 'state',
    'new_session', 'save_session', 'load_session', 'version',
]
