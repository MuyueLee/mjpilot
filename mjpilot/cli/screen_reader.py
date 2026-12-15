"""屏读模式：把 view 压成一行行可朗读文本。"""
from ..core.tiles import tname

def speak_view(view: dict) -> list[str]:
    me = view['me']
    hand = ' '.join(tname(t) for t in me['hand']) or '无'
    miss = me.get('missing_cn') or '未定'
    res = me.get('missing_residue')
    tail = f"，残留 {res}" if res is not None else ''
    melds = me.get('melds') or []
    meld_txt = '，'.join(f"{m['kind_cn']} {tname(m['tile'])}" for m in melds) or '无'
    lines = [f"[{view['round']}局 剩{view['wall_left']}] 轮到你。手牌 {hand}。缺{miss}{tail}，副露 {meld_txt}。"]
    if view.get('river'):
        recent = ' '.join(tname(t) for t in view['river'][-6:])
        lines.append(f"牌河 {len(view['river'])} 张，最近 {recent}。")
    return lines

def speak_prompt(hint: str) -> str:
    return f"提示: {hint}"

def speak_settle(delta: dict, total: dict) -> str:
    d = '  '.join(f"{k} {v:+d}" for k, v in delta.items())
    t = '  '.join(f"{k} {v}" for k, v in total.items())
    return f"结算 本局 {d}。总分 {t}。按 Enter 听明细。"
