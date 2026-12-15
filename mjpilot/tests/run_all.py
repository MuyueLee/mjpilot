"""聚合运行 unittest 测试：python3 -m mjpilot.tests.run_all"""
import unittest, sys

if __name__ == '__main__':
    loader = unittest.TestLoader()
    suite = loader.discover('mjpilot/tests', pattern='test_*.py', top_level_dir='.')
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
