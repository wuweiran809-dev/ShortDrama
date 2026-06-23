"""续接的 DB 管线集成测试（真 sqlite，无 ffmpeg/GPU）：验证 continue_prev 列与解锁 SQL。"""
import os
import tempfile

from app import db as D
from app import queue as Q


def _mkdb():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    D.init_db(path)
    con = D.connect(path)
    con.execute("INSERT INTO users(username,password_hash,role) VALUES('u','x','user')")
    uid = con.execute("SELECT id FROM users WHERE username='u'").fetchone()["id"]
    return con, path, uid


def test_create_job_persists_continue_prev():
    con, path, uid = _mkdb()
    try:
        jid = Q.create_job(con, uid, mode="i2v", prompt="p", width=480, height=832,
                           length=49, steps=4, status="blocked", continue_prev=1,
                           project_id=1, episode_id=7, shot_no=3)
        row = con.execute("SELECT continue_prev, status FROM jobs WHERE id=?", (jid,)).fetchone()
        assert row["continue_prev"] == 1
        assert row["status"] == "blocked"
        # 默认 0
        jid2 = Q.create_job(con, uid, mode="t2v", prompt="p", width=480, height=832, length=49, steps=4)
        assert con.execute("SELECT continue_prev FROM jobs WHERE id=?", (jid2,)).fetchone()["continue_prev"] == 0
    finally:
        con.close()
        os.remove(path)


def test_portrait_unblock_skips_continuation_jobs():
    """portrait_pass 的解锁 SQL 带 continue_prev=0，绝不能误解锁续接镜；continuation 的 SQL 则能解锁它。"""
    con, path, uid = _mkdb()
    try:
        cont = Q.create_job(con, uid, mode="i2v", prompt="p", width=480, height=832, length=49, steps=4,
                            status="blocked", continue_prev=1, character_id=5, episode_id=7, shot_no=2)
        # portrait_pass 解锁语句（应跳过续接镜）
        con.execute("UPDATE jobs SET status='pending', input_asset_id=? "
                    "WHERE character_id=? AND status='blocked' AND continue_prev=0", (99, 5))
        assert con.execute("SELECT status FROM jobs WHERE id=?", (cont,)).fetchone()["status"] == "blocked"
        # continuation_pass 解锁语句（应解锁它并设 input_asset_id）
        con.execute("UPDATE jobs SET status='pending', mode='i2v', input_asset_id=? "
                    "WHERE id=? AND status='blocked'", (42, cont))
        r = con.execute("SELECT status, input_asset_id FROM jobs WHERE id=?", (cont,)).fetchone()
        assert r["status"] == "pending" and r["input_asset_id"] == 42
    finally:
        con.close()
        os.remove(path)
