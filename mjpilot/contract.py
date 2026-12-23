#!/usr/bin/env python3
"""共享契约测试向量 runner（CLI/Android/iOS/鸿蒙/CI 共用）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mjpilot.core.rules import Rules
from mjpilot.core.state import Game
from mjpilot.core import score as score_mod


def default_vectors_dir() -> Path:
    """优先包内数据（发行包），其次仓库 tests/vectors。"""
    pkg = Path(__file__).resolve().parent / 'vectors'
    if pkg.is_dir():
        return pkg
    return Path(__file__).resolve().parents[1] / 'tests' / 'vectors'


def norm(value):
    """JSON 规范化：字典键统一成字符串，递归处理 tuple/list。"""
    if isinstance(value, dict):
        return {str(k): norm(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [norm(v) for v in value]
    return value


def _rules(value):
    if isinstance(value, Rules):
        return value
    if isinstance(value, dict):
        return Rules(**value)
    return value


def _run_game(vector: dict) -> dict:
    inp = vector['input']
    rules = Rules(**inp.get('rules', {}))
    game = Game(int(inp['seed']), rules)
    for step in vector.get('actions', []):
        game.apply(int(step['seat']), step['action'])
    if not game.over:
        raise AssertionError('game vector 未结束')
    game.settle()
    callers, no_call = game.check_call() if game.is_liuju() else ({}, [])
    return {
        'over': True,
        'liuju': game.is_liuju(),
        'delta': [int(game.delta.get(i, 0)) for i in range(4)],
        'win_log': game.win_log,
        'settle_ledger': game.settle_ledger,
        'pigs': game.pigs(),
        'callers': {str(k): int(v) for k, v in callers.items()},
        'no_call': list(no_call),
    }


def _run_rule(vector: dict) -> dict:
    fn_name = vector.get('function')
    fn = getattr(score_mod, fn_name, None)
    if not callable(fn):
        raise AssertionError(f'未知规则函数: {fn_name}')
    args = [norm(a) for a in vector.get('args', [])]
    kwargs = dict(vector.get('kwargs', {}))
    if 'rules' in kwargs:
        kwargs['rules'] = _rules(kwargs['rules'])
    result = fn(*args, **kwargs)
    if fn_name == 'transfer_kong':
        return {'delta': result}
    if fn_name in ('settle',):
        return {'delta': result}
    if fn_name in ('settle_detail',):
        return result
    return result


def validate_vector(vector: dict) -> None:
    if not isinstance(vector, dict):
        raise AssertionError('向量必须是 JSON 对象')
    if vector.get('schema') != 'mjpilot.vector/v1':
        raise AssertionError(f"schema 非法: {vector.get('schema')!r}")
    if not vector.get('id'):
        raise AssertionError('缺少 id')
    kind = vector.get('kind')
    if kind not in ('game', 'rule'):
        raise AssertionError(f'未知 kind: {kind!r}')
    if 'expected' not in vector:
        raise AssertionError('缺少 expected')
    if kind == 'game' and ('input' not in vector or 'actions' not in vector):
        raise AssertionError('game 向量缺少 input/actions')
    if kind == 'rule' and not vector.get('function'):
        raise AssertionError('rule 向量缺少 function')


def run_one(vector: dict) -> None:
    validate_vector(vector)
    kind = vector.get('kind')
    if kind == 'game':
        actual = _run_game(vector)
    elif kind == 'rule':
        actual = _run_rule(vector)
    else:
        raise AssertionError(f'未知 kind: {kind!r}')
    expected = norm(vector.get('expected', {}))
    actual = norm(actual)
    if actual != expected:
        # 给出最小差异，方便添加新 bug 向量时定位
        keys = sorted(set(actual) | set(expected))
        diff = {k: (expected.get(k), actual.get(k)) for k in keys if expected.get(k) != actual.get(k)}
        raise AssertionError(f"向量不匹配 {vector.get('id')}: {diff}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default=str(default_vectors_dir()))
    ap.add_argument('--filter', default='', help='只跑 id 含该子串的向量')
    args = ap.parse_args(argv)
    base = Path(args.dir)
    if not base.is_dir():
        print(f'FAIL: 向量目录不存在: {base}', file=sys.stderr)
        return 1
    files = sorted(base.rglob('*.json'))
    files = [p for p in files if p.name != 'schema.json']
    if not files:
        print(f'FAIL: 向量目录为空: {base}', file=sys.stderr)
        return 1
    failed = 0
    passed = 0
    matched = 0
    for path in files:
        try:
            vector = json.loads(path.read_text(encoding='utf-8'))
        except Exception as exc:
            if args.filter:
                continue
            failed += 1
            print(f'FAIL {path.relative_to(base)}: JSON 解析失败: {exc}', file=sys.stderr)
            continue
        if args.filter and args.filter not in str(vector.get('id', '')):
            continue
        matched += 1
        try:
            run_one(vector)
            passed += 1
        except Exception as exc:
            failed += 1
            print(f'FAIL {path.relative_to(base)}: {exc}', file=sys.stderr)
    if matched == 0:
        print(f'FAIL: 没有匹配的向量 (filter={args.filter!r}, dir={base})', file=sys.stderr)
        return 1
    print(f'vectors: passed={passed} failed={failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())


def bridge_smoke() -> dict:
    """在平台内实际走一遍移动 bridge 的 create/auto_step/state/save/load。"""
    try:
        import tempfile
        from .bridge import Table
        t = Table(tempfile.mkdtemp(), level='normal', seed=1)
        t.auto_step()
        state = json.loads(t.state())
        if state.get('contract_version') != 'mobile-view/v1':
            raise AssertionError('bridge 契约版本缺失')
        if 'actions' not in state or 'players' not in state:
            raise AssertionError('bridge ui_state 字段缺失')
        raw = json.dumps(t.save_state(), ensure_ascii=False)
        h = Table.from_state(json.loads(raw))
        if json.loads(t.state()) != json.loads(h.state()):
            raise AssertionError('bridge 会话 save/restore 不一致')
        return {'ok': True}
    except Exception as exc:  # noqa: BLE001
        return {'ok': False, 'error': str(exc)}


def selftest(vectors_dir: str | None = None) -> dict:
    """供平台桥接调用：返回通过/失败摘要，不打印。"""
    import tempfile
    base = Path(vectors_dir) if vectors_dir else default_vectors_dir()
    passed = failed = 0
    failures = []
    if not base.is_dir():
        return {'ok': False, 'passed': 0, 'failed': 0, 'failures': [],
                'error': f'vectors dir not found: {base}'}
    for path in sorted(base.rglob('*.json')):
        if path.name == 'schema.json':
            continue
        try:
            run_one(json.loads(path.read_text(encoding='utf-8')))
            passed += 1
        except Exception as exc:  # 保留失败路径，平台层只读摘要
            failed += 1
            failures.append({'file': str(path.relative_to(base)), 'error': str(exc)})
    if passed == 0 and failed == 0:
        return {'ok': False, 'passed': 0, 'failed': 0, 'failures': [],
                'error': f'no vectors found: {base}'}
    bridge = bridge_smoke()
    return {'ok': failed == 0 and bool(bridge.get('ok')), 'passed': passed,
            'failed': failed, 'failures': failures, 'bridge': bridge}
