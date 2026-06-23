"""create_project 的剧集名称逻辑测试（真 sqlite）。"""
import os
import tempfile

from app import db as D
from app import series as S


def _mkdb():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    D.init_db(path)
    con = D.connect(path)
    con.execute("INSERT INTO users(username,password_hash,role) VALUES('u','x','user')")
    uid = con.execute("SELECT id FROM users WHERE username='u'").fetchone()["id"]
    return con, path, uid


def test_create_project_uses_explicit_name():
    con, path, uid = _mkdb()
    try:
        pid = S.create_project(con, uid, idea="重生归来手撕渣男商战逆袭", genre="都市", name="豪门弃女归来")
        assert con.execute("SELECT name FROM projects WHERE id=?", (pid,)).fetchone()["name"] == "豪门弃女归来"
    finally:
        con.close()
        os.remove(path)


def test_create_project_falls_back_to_idea_then_default():
    con, path, uid = _mkdb()
    try:
        # 名称留空白 → 用 idea 前 40 字
        pid = S.create_project(con, uid, idea="重生归来手撕渣男", genre="都市", name="   ")
        assert con.execute("SELECT name FROM projects WHERE id=?", (pid,)).fetchone()["name"] == "重生归来手撕渣男"
        # 名称和 idea 都空 → 未命名
        pid2 = S.create_project(con, uid, idea="", genre="都市", name="")
        assert con.execute("SELECT name FROM projects WHERE id=?", (pid2,)).fetchone()["name"] == "未命名"
    finally:
        con.close()
        os.remove(path)
