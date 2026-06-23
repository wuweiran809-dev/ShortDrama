"""专业模式「原片增长」续接的 DB 管线测试（真 sqlite，无 ffmpeg）。"""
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


def test_create_job_append_to_persists():
    con, path, uid = _mkdb()
    try:
        src = Q.create_job(con, uid, mode="t2v", prompt="base", width=480, height=832, length=49, steps=4)
        seg = Q.create_job(con, uid, mode="i2v", prompt="more", width=480, height=832, length=49, steps=4, append_to=src)
        assert con.execute("SELECT append_to FROM jobs WHERE id=?", (seg,)).fetchone()["append_to"] == src
        assert con.execute("SELECT append_to FROM jobs WHERE id=?", (src,)).fetchone()["append_to"] is None
    finally:
        con.close()
        os.remove(path)


def test_gallery_excludes_append_segments():
    """作品库 standalone 查询(project_id IS NULL AND append_to IS NULL)必须排除续接段。"""
    con, path, uid = _mkdb()
    try:
        src = Q.create_job(con, uid, mode="t2v", prompt="base", width=480, height=832, length=49, steps=4)
        seg = Q.create_job(con, uid, mode="i2v", prompt="more", width=480, height=832, length=49, steps=4, append_to=src)
        ids = [r["id"] for r in con.execute(
            "SELECT id FROM jobs WHERE project_id IS NULL AND append_to IS NULL ORDER BY id").fetchall()]
        assert src in ids
        assert seg not in ids
    finally:
        con.close()
        os.remove(path)


def test_append_concat_uses_dedup_on_segment():
    """续接拼接 = [源不去帧, 段去重复首帧]，复用 continuity.build_stitch_filtergraph。"""
    from app import continuity
    fg, _ = continuity.build_stitch_filtergraph([False, True], fps=24)
    # 源(0)不去帧
    assert "[0:v]fps=24" in fg and "[0:v]trim" not in fg
    # 续接段(1)去重复首帧
    assert "[1:v]trim=start_frame=1,setpts=PTS-STARTPTS,fps=24" in fg
    assert "concat=n=2:v=1:a=0[outv]" in fg
