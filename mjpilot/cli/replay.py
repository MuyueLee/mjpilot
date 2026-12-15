"""回放：读 sqlite 事件流逐帧重放。"""
import sys, time
from ..store import db


def run_replay(game_id: str, speed: float = 1.0, limit: int = 0):
    try:
        meta, events = db.load_game(game_id)
    except KeyError:
        print(f'[错误] 找不到对局 {game_id}')
        _list_games()
        return 2
    names = {str(i): n for i, n in enumerate(meta.get('nicks') or ['东', '南', '西', '北'])}
    print(f"回放 {game_id}  种子 {meta.get('seed')}  {len(events)} 事件")
    n = 0
    for ev in events:
        n += 1
        if limit and n > limit:
            break
        e = ev.get('e') or ev.get('event')
        seat = ev.get('seat')
        who = names.get(str(seat), '?') if seat is not None else '-'
        extra = ''
        if e == 'draw':
            extra = f" 牌墙 {ev.get('left', '?')}"
        elif e in ('discard', 'pung', 'kong'):
            extra = f" tile={ev.get('tile')}"
        elif e == 'win':
            extra = f" {' '.join(ev.get('types') or [])} {ev.get('capped')} 番"
        print(f"{n:4d} [{e}] {who}{extra}")
        if speed > 0:
            time.sleep(min(0.5, 0.05 / speed))
    if meta.get('delta'):
        print('结算:', meta['delta'])
    return 0


def _list_games(limit: int = 20) -> int:
    """列出库里最近的对局，方便直接复制 game_id。"""
    try:
        rows = db.recent_games(limit)
    except AttributeError:
        rows = db.list_games(limit) if hasattr(db, 'list_games') else []
    if not rows:
        print('（库里还没有对局记录）')
        return 0
    print('最近对局：')
    for r in rows:
        print(f"  {r.get('game_id'):22s} 种子 {r.get('seed')}  {r.get('reason') or ''}")
    return 0
