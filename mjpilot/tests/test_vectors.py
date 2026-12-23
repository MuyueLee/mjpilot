"""跨平台契约向量必须作为普通测试的一部分自动跑。"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestContractVectors(unittest.TestCase):
    def test_vectors(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / 'tests' / 'run_vectors.py')],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == '__main__':
    unittest.main()
