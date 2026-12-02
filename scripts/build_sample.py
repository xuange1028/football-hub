# -*- coding: utf-8 -*-
"""重新构建内置示例数据（数据更新后运行一次并提交 data/sample/）。

用法：python scripts/build_sample.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.builder import build_dataset          # noqa: E402
from config import RAW_DIR, SAMPLE_DIR          # noqa: E402

if __name__ == "__main__":
    meta = build_dataset(RAW_DIR, SAMPLE_DIR)
    print("示例数据构建完成：", meta)
