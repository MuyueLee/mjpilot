"""算法边界回归：core/agents 不直接依赖平台时钟或文件/网络。"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class TestCoreBoundary(unittest.TestCase):
    def test_core_no_time_or_io(self):
        files = list((ROOT / 'mjpilot' / 'core').glob('*.py'))
        for p in files:
            text = p.read_text(encoding='utf-8')
            self.assertNotIn('import time', text, p.name)
            self.assertNotIn('time.', text, p.name)
            self.assertNotIn('open(', text, p.name)
            self.assertNotIn('socket', text, p.name)
            self.assertNotIn('subprocess', text, p.name)

    def test_agents_profiles_and_ai_no_direct_io_or_time(self):
        for name in ('profiles.py', 'rule_ai.py'):
            p = ROOT / 'mjpilot' / 'agents' / name
            text = p.read_text(encoding='utf-8')
            self.assertNotIn('import time', text, name)
            self.assertNotIn('time.', text, name)
            self.assertNotIn('open(', text, name)
            self.assertNotIn('os.', text, name)


if __name__ == '__main__':
    unittest.main()
