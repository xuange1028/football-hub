# -*- coding: utf-8 -*-
"""密钥保险箱：把 API Token 用口令加密后随仓库发布。

原理（答辩可讲）：
1. 口令 -> PBKDF2-SHA256 迭代 20 万次 -> 32 字节对称密钥
   （PBKDF2 让暴力试密码的代价很高）；
2. 用 Fernet（业界标准对称加密方案，cryptography 库）加密 token，
   密文写入 data/secret.enc 随仓库提交；
3. 运行时输入正确口令才能解出 token；口令错误返回 None，
   网站自动退化为“无实时比分”模式。

安全边界（务必如实理解）：
- 能防：公开仓库被爬虫直接抓走明文 token 滥用；
- 不能防：拿到口令的人（口令就是唯一的秘密），这与任何口令系统一致。
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from config import BASE_DIR

VAULT_FILE = BASE_DIR / "data" / "secret.enc"
SALT = b"football-hub-vault-v1"     # 固定盐值
PBKDF2_ITERATIONS = 200_000         # PBKDF2 迭代次数（越大暴力破解越慢）


def _key_from_password(password: str) -> bytes:
    """口令 -> 32 字节 Fernet 密钥。"""
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                              SALT, PBKDF2_ITERATIONS, 32)
    return base64.urlsafe_b64encode(key)


def encrypt_token(token: str, password: str) -> bytes:
    """加密 token，返回密文（bytes）。"""
    return Fernet(_key_from_password(password)).encrypt(token.encode("utf-8"))


def decrypt_token(password: str):
    """口令正确返回 token 字符串；错误或文件不存在返回 None。"""
    if not VAULT_FILE.exists():
        return None
    try:
        raw = VAULT_FILE.read_bytes()
        return Fernet(_key_from_password(password)).decrypt(raw).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
