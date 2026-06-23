"""认证：stdlib pbkdf2-sha256 口令哈希 + 用户增查 + 种子 admin。
不依赖外部加密库（避免 passlib/bcrypt 版本坑），对内部工具足够。"""
import base64
import hashlib
import hmac
import os
import sqlite3

_ITERATIONS = 200_000


def hash_password(p: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", p.encode("utf-8"), salt, _ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        _ITERATIONS, base64.b64encode(salt).decode(), base64.b64encode(dk).decode()
    )


def verify_password(p: str, stored: str) -> bool:
    try:
        algo, iters, salt_b64, dk_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        dk = hashlib.pbkdf2_hmac("sha256", p.encode("utf-8"), salt, int(iters))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def get_user(con: sqlite3.Connection, username: str):
    return con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()


def create_user(con, username: str, password: str, role: str = "user"):
    con.execute(
        "INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
        (username, hash_password(password), role),
    )
    return get_user(con, username)


def ensure_admin(con, username: str, password: str):
    if not get_user(con, username):
        create_user(con, username, password, role="admin")


def authenticate(con, username: str, password: str):
    u = get_user(con, username)
    if u and u["is_active"] and verify_password(password, u["password_hash"]):
        return u
    return None
