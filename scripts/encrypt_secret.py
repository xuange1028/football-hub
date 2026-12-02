# -*- coding: utf-8 -*-
"""一次性工具：把 secret.py 里的 FD_API_TOKEN 加密写入 data/secret.enc。

用法：
    python scripts/encrypt_secret.py "你的密码"

生成的 data/secret.enc 可以随仓库提交（没有密码无法解开）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import FD_API_TOKEN          # noqa: E402
from src.vault import encrypt_token     # noqa: E402

if __name__ == "__main__":
    if not FD_API_TOKEN:
        print("secret.py 里没有 FD_API_TOKEN，先填写再运行。")
        sys.exit(1)
    password = sys.argv[1] if len(sys.argv) > 1 else input("设置加密密码: ")
    if len(password) < 8:
        print("密码太短（至少 8 位）。")
        sys.exit(1)
    out = ROOT / "data" / "secret.enc"
    out.write_bytes(encrypt_token(FD_API_TOKEN, password))
    print(f"已加密写入 {out}（可随仓库提交；密码请私下分享给同学）")
