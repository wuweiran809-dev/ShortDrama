"""GPU/算力监控：WebSocket 实时推送 worker 状态 + REST 快照兜底。"""
import asyncio

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from itsdangerous import BadData

from app.deps import get_con, current_user
from app.db import connect

router = APIRouter()


def _job_age_expr(con, col):
    pg = getattr(con, "dialect", "sqlite") == "postgres"
    return (f"EXTRACT(EPOCH FROM (now() - {col}))" if pg
            else f"(julianday('now') - julianday({col})) * 86400")


def _recent_activity(con, limit=40):
    """最近的任务事件流(完成/失败/在渲染/排队变化)——给前端当“实时日志”。"""
    age = _job_age_expr(con, "j.updated_at")
    rows = con.execute(
        f"""SELECT j.id, j.status, j.shot_no, j.is_portrait, j.error_msg, j.worker_id,
                   p.name AS project_name, e.episode_no, {age} AS age_sec
            FROM jobs j
            LEFT JOIN projects p ON p.id = j.project_id
            LEFT JOIN episodes e ON e.id = j.episode_id
            ORDER BY j.updated_at DESC, j.id DESC LIMIT {int(limit)}""").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["age_sec"] = float(d["age_sec"]) if d.get("age_sec") is not None else None
        out.append(d)
    return out


def _queue_breakdown(con):
    """排队中的任务按项目分组(保持领取顺序)，让用户看清“前面排的是谁的、各多少镜、从第几位起”。"""
    rows = con.execute(
        """SELECT j.id, j.project_id, j.is_portrait, p.name AS project_name
           FROM jobs j LEFT JOIN projects p ON p.id = j.project_id
           WHERE j.status='pending' ORDER BY j.created_at, j.id""").fetchall()
    seen, groups = {}, []
    for i, r in enumerate(rows):
        if r["project_id"]:
            key, name = ("p", r["project_id"]), (r["project_name"] or ("项目#%d" % r["project_id"]))
        elif r["is_portrait"]:
            key, name = ("portrait",), "定妆照"
        else:
            key, name = ("other",), "独立任务"
        if key not in seen:
            seen[key] = {"name": name, "project_id": r["project_id"], "count": 0, "first_pos": i + 1}
            groups.append(seen[key])
        seen[key]["count"] += 1
    return groups


def _snapshot(con):
    age = _job_age_expr(con, "last_heartbeat_at")
    wrows = con.execute(
        f"SELECT worker_id, name, gpu_model, status, current_job_id, {age} AS age_sec,"
        f" gpu_util, vram_used, vram_total, gpu_temp FROM workers ORDER BY last_heartbeat_at DESC").fetchall()
    workers = []
    for r in wrows:
        d = dict(r)
        for k in ("age_sec", "gpu_util", "vram_used", "vram_total", "gpu_temp"):
            if d.get(k) is not None:
                d[k] = float(d[k])
        workers.append(d)
    qrows = con.execute(
        "SELECT status, COUNT(*) c FROM jobs WHERE status IN ('pending','leased','running') GROUP BY status").fetchall()
    queue = {r["status"]: r["c"] for r in qrows}
    return {"workers": workers, "queue": queue,
            "recent": _recent_activity(con), "queue_breakdown": _queue_breakdown(con)}


@router.get("/api/monitor/workers")
def monitor_workers(con=Depends(get_con), u=Depends(current_user)):
    return _snapshot(con)


def _ws_uid(websocket: WebSocket):
    tok = websocket.cookies.get("session")
    if not tok:
        return None
    try:
        data = websocket.app.state.serializer.loads(tok)
    except BadData:
        return None
    return data.get("uid") if isinstance(data, dict) else None


@router.websocket("/api/ws/workers")
async def ws_workers(websocket: WebSocket):
    if _ws_uid(websocket) is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    settings = websocket.app.state.settings

    def snap():
        con = connect(settings.db_path)
        try:
            return _snapshot(con)
        finally:
            con.close()

    try:
        while True:
            await websocket.send_json(await asyncio.to_thread(snap))
            await asyncio.sleep(3)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


@router.websocket("/api/ws/project/{pid}")
async def ws_project(websocket: WebSocket, pid: int):
    """项目实时推送：每 3s 把项目详情(集/镜状态)快照推给前端，替代轮询，任务进度即时更新。"""
    uid = _ws_uid(websocket)
    if uid is None:
        await websocket.close(code=4401)
        return
    settings = websocket.app.state.settings

    def authorized():
        con = connect(settings.db_path)
        try:
            p = con.execute("SELECT owner_id FROM projects WHERE id=?", (pid,)).fetchone()
            if not p:
                return False
            if p["owner_id"] == uid:
                return True
            u = con.execute("SELECT role FROM users WHERE id=?", (uid,)).fetchone()
            return bool(u and u["role"] == "admin")
        finally:
            con.close()

    if not await asyncio.to_thread(authorized):
        await websocket.close(code=4403)
        return
    await websocket.accept()

    def snap():
        from app.routers.series_routes import _project_detail
        con = connect(settings.db_path)
        try:
            return _project_detail(con, pid)
        finally:
            con.close()

    try:
        while True:
            data = await asyncio.to_thread(snap)
            if data is not None:
                await websocket.send_json(jsonable_encoder(data))
            await asyncio.sleep(3)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
