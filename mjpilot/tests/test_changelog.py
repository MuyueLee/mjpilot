"""变更日志的可维护性守门：结构化条目必须合法、版本号必须对得上。"""
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from mjpilot import __version__


class TestChangelog(unittest.TestCase):
    def test_check_passes(self):
        """`tools/changelog.py check` 必须通过（schema、版本、路径）。"""
        r = subprocess.run([sys.executable, 'tools/changelog.py', 'check'],
                           capture_output=True, text=True, cwd=ROOT, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_jsonl_is_json_lines(self):
        path = os.path.join(ROOT, 'changelog.jsonl')
        self.assertTrue(os.path.exists(path))
        with open(path, encoding='utf-8') as f:
            lines = [l for l in f if l.strip()]
        self.assertGreater(len(lines), 0)
        for l in lines:
            json.loads(l)

    def test_latest_entry_matches_version(self):
        with open(os.path.join(ROOT, 'changelog.jsonl'), encoding='utf-8') as f:
            rows = [json.loads(l) for l in f if l.strip()]
        def key(v):
            return tuple(int(x) for x in v.split('.')[:3])
        newest = max((r['version'] for r in rows), key=key)
        self.assertEqual(newest, __version__,
                         f'changelog 最新版本 {newest} 与 __version__ {__version__} 不一致')

    def test_markdown_is_generated(self):
        """CHANGELOG.md 必须与 jsonl 同步（不得手改）。"""
        md = os.path.join(ROOT, 'CHANGELOG.md')
        self.assertTrue(os.path.exists(md))
        head = open(md, encoding='utf-8').read(200)
        self.assertIn('由 `tools/changelog.py render`', head)
        self.assertIn(f'## v{__version__}', open(md, encoding='utf-8').read())


if __name__ == '__main__':
    unittest.main()
