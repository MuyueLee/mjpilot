import unittest, sys
sys.path.insert(0, '.')
from mjpilot.cli.input import parse, prompt
from mjpilot.core.errors import Err

class TestInput(unittest.TestCase):
    def test_discard(self):
        self.assertEqual(parse('3', 14, ['discard']), {'kind': 'discard', 'index': 2})
        self.assertEqual(parse('14', 14, ['discard']), {'kind': 'discard', 'index': 13})

    def test_keys(self):
        for k, kind in [('p', 'pung'), ('k', 'kong'), ('h', 'win'), ('', 'pass'), (' ', 'pass')]:
            self.assertEqual(parse(k, 14, [kind])['kind'], kind)

    def test_illegal_key(self):
        with self.assertRaises(Err):
            parse('p', 13, ['discard'])

    def test_illegal_tile(self):
        with self.assertRaises(Err):
            parse('0', 14, ['discard'])
        with self.assertRaises(Err):
            parse('15', 14, ['discard'])
        with self.assertRaises(Err):
            parse('x', 14, ['discard'])

    def test_prompt(self):
        p = prompt(['discard', 'pung', 'win', 'pass'], 11)
        self.assertIn('1-11 打牌', p)
        self.assertIn('p 碰', p)
        self.assertNotIn('k 杠', p)

if __name__ == '__main__':
    unittest.main()
