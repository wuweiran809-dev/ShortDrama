import threading
import time

from app.db import insert_returning_id

# 进程级写锁：v1 单业务实例下序列化 lease，配合各语句自动提交即可保证不重复领取。
# 多业务实例时应改用 PG 的 SELECT ... FOR UPDATE SKIP LOCKED（见注）。
_db_lock = threading.RLock()


def create_job(con, owner_id, *, mode, prompt, width, height, length, steps,
               negative_prompt=None, preset_name=None, seed=0, input_asset_id=None,
               project_id=None, episode_id=None, shot_no=None, shot_summary=None,
               dialogue=None, speaker=None, character_id=None, needs_lipsync=0,
               is_portrait=0, continue_prev=0, append_to=None, voice=None, status='pending'):
    with _db_lock:
        return insert_returning_id(
            con,
            """INSERT INTO jobs(owner_id,status,mode,prompt,negative_prompt,preset_name,width,height,length,steps,seed,
                                input_asset_id,project_id,episode_id,shot_no,shot_summary,
                                dialogue,speaker,character_id,needs_lipsync,is_portrait,continue_prev,append_to,voice)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (owner_id, status, mode, prompt, negative_prompt, preset_name, width, height, length, steps, seed,
             input_asset_id, project_id, episode_id, shot_no, shot_summary,
             dialogue, speaker, character_id, needs_lipsync, is_portrait, continue_prev, append_to, voice))


def lease(con, worker_id, *, ttl):
    with _db_lock:
        row = con.execute(
            "SELECT id FROM jobs WHERE status='pending' ORDER BY created_at, id LIMIT 1"
        ).fetchone()
        if not row:
            return None
        jid = row["id"]
        con.execute(
            """UPDATE jobs SET status='leased', worker_id=?, lease_expires_at=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (worker_id, time.time() + ttl, jid))
        return con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()


def mark_running(con, jid, worker_id):
    with _db_lock:
        con.execute(
            "UPDATE jobs SET status='running', worker_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=? AND status IN ('leased','running')",
            (worker_id, jid))


def mark_succeeded(con, jid, *, result_path, result_storage, duration_s, size_bytes):
    with _db_lock:
        con.execute(
            """UPDATE jobs SET status='succeeded', result_path=?, result_storage=?,
               duration_s=?, size_bytes=?, error_msg=NULL, lease_expires_at=NULL, updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status IN ('leased','running')""",
            (result_path, result_storage, duration_s, size_bytes, jid))


def mark_failed(con, jid, error):
    with _db_lock:
        con.execute(
            "UPDATE jobs SET status='failed', error_msg=?, lease_expires_at=NULL, updated_at=CURRENT_TIMESTAMP WHERE id=? AND status IN ('leased','running')",
            (error, jid))


def retry(con, jid):
    with _db_lock:
        con.execute(
            """UPDATE jobs SET status='pending', worker_id=NULL, lease_expires_at=NULL,
               error_msg=NULL, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
            (jid,))


def reap_expired(con, *, max_retry):
    with _db_lock:
        now = time.time()
        rows = con.execute(
            """SELECT id, retry_count FROM jobs
               WHERE status IN ('leased','running') AND lease_expires_at IS NOT NULL AND lease_expires_at < ?""",
            (now,)).fetchall()
        for r in rows:
            if r["retry_count"] >= max_retry:
                con.execute(
                    "UPDATE jobs SET status='failed', error_msg='lease expired (max retry)', lease_expires_at=NULL, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (r["id"],))
            else:
                con.execute(
                    """UPDATE jobs SET status='pending', worker_id=NULL, lease_expires_at=NULL,
                       retry_count=retry_count+1, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                    (r["id"],))
        return len(rows)


def reap_dead_workers(con, *, stale_sec, max_retry):
    """看门狗：心跳超时的 worker 视为掉线，立刻回收它名下在跑的任务回队列，
    不必傻等 30min 租约 TTL（解决“节点挂了任务一直不动”）。stale_sec<=0 关闭。
    注意：要安全(不误杀正在渲染的任务)，stale_sec 必须 > worker 两次心跳的最大间隔。
    带后台心跳的 worker 才能把它调到 180；旧 worker 请保持默认(==租约 TTL)。"""
    if stale_sec <= 0:
        return 0
    with _db_lock:
        pg = getattr(con, "dialect", "sqlite") == "postgres"
        age = ("EXTRACT(EPOCH FROM (now() - w.last_heartbeat_at))" if pg
               else "(julianday('now') - julianday(w.last_heartbeat_at)) * 86400")
        rows = con.execute(
            f"""SELECT j.id, j.retry_count FROM jobs j
                JOIN workers w ON w.worker_id = j.worker_id
                WHERE j.status IN ('leased','running')
                  AND w.last_heartbeat_at IS NOT NULL
                  AND {age} > ?""",
            (stale_sec,)).fetchall()
        for r in rows:
            if r["retry_count"] >= max_retry:
                con.execute(
                    "UPDATE jobs SET status='failed', error_msg='worker offline (max retry)', lease_expires_at=NULL, worker_id=NULL, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (r["id"],))
            else:
                con.execute(
                    """UPDATE jobs SET status='pending', worker_id=NULL, lease_expires_at=NULL,
                       retry_count=retry_count+1, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                    (r["id"],))
        return len(rows)
