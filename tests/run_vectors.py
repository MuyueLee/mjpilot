#!/usr/bin/env python3
"""兼容入口：向量 runner 本体在 mjpilot.contract。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mjpilot.contract import main

if __name__ == '__main__':
    raise SystemExit(main())
