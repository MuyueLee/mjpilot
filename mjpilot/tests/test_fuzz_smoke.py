"""小规模随机不变量快检；完整 1,000 局用 tools/fuzz_games.py。"""
import unittest
from tools import fuzz_games


class TestFuzzSmoke(unittest.TestCase):
    def test_twenty_games(self):
        for i in range(20):
            fuzz_games.run_one(9000 + i, exchange=((9000 + i) % 5 == 0))


if __name__ == '__main__':
    unittest.main()
