import hmac
import sqlite3

from fastapi import Request, HTTPException, Depends
from itsdangerous import URLSafeSerializer, BadData


def get_con(request: Request) -> sqlite3.Connection:
    return request.app.state.con


def get_serializer(request: Request) -> URLSafeSerializer:
    return request.app.state.serializer


def current_user(request: Request):
    tok = request.cookies.get("session")
    if not tok:
        raise HTTPException(401, "not logged in")
    try:
        data = request.app.state.serializer.loads(tok)
    except BadData:  # 覆盖 BadSignature / BadPayload，避免 500
        raise HTTPException(401, "bad session")
    uid = data.get("uid") if isinstance(data, dict) else None
    if uid is None:
        raise HTTPException(401, "bad session")
    u = request.app.state.con.execute(
        "SELECT * FROM users WHERE id=? AND is_active=1", (uid,)
    ).fetchone()
    if not u:
        raise HTTPException(401, "user gone")
    return u


def require_admin(u=Depends(current_user)):
    if u["role"] != "admin":
        raise HTTPException(403, "admin only")
    return u


def require_worker(request: Request):
    auth = request.headers.get("authorization", "")
    expected = "Bearer " + request.app.state.settings.worker_token
    if not hmac.compare_digest(auth, expected):
        raise HTTPException(401, "bad worker token")
