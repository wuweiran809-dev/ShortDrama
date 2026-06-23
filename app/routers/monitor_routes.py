"""GPU/算力监控：WebSocket 实时推送 worker 状态 + REST 快照兜底。"""
import asyncio

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from itsdangerous import BadData

from app.deps import get_con, current_user
from app.db import connect

router = APIRouter()


def _snapshot(con):
    pg = getattr(con, "dialect", "sqlite") == "postgres"
    age = ("EXTRACT(EPOCH FROM (now() - last_heartbeat_at))" if pg
           else "(julianday('now') - julianday(last_heartbeat_at)) * 86400")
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
    return {"workers": workers, "queue": queue}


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
