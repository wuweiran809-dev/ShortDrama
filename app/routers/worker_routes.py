import os

from fastapi import APIRouter, Depends, Request, UploadFile, File, Form, Response
from fastapi.responses import FileResponse

from app.deps import get_con, require_worker
from app import queue

router = APIRouter(dependencies=[Depends(require_worker)])


@router.post("/api/worker/register")
def register(body: dict, con=Depends(get_con)):
    con.execute(
        """INSERT INTO workers(worker_id,name,gpu_model,status,last_heartbeat_at)
           VALUES(?,?,?, 'online', CURRENT_TIMESTAMP)
           ON CONFLICT(worker_id) DO UPDATE SET name=excluded.name,
           gpu_model=excluded.gpu_model, status='online', last_heartbeat_at=CURRENT_TIMESTAMP""",
        (body["worker_id"], body.get("name"), body.get("gpu_model")))
    return {"ok": True}


@router.post("/api/worker/heartbeat")
def heartbeat(body: dict, con=Depends(get_con)):
    con.execute(
        "UPDATE workers SET status=?, current_job_id=?, last_heartbeat_at=CURRENT_TIMESTAMP,"
        " gpu_util=?, vram_used=?, vram_total=?, gpu_temp=? WHERE worker_id=?",
        (body.get("status", "online"), body.get("current_job_id"),
         body.get("gpu_util"), body.get("vram_used"), body.get("vram_total"), body.get("gpu_temp"),
         body["worker_id"]))
    return {"ok": True}


DEFAULT_NARRATOR_VOICE = "zh-CN-YunjianNeural"


@router.post("/api/worker/lease")
def lease(body: dict, request: Request, con=Depends(get_con)):
    ttl = request.app.state.settings.lease_ttl_sec
    j = queue.lease(con, body["worker_id"], ttl=ttl)
    if not j:
        return Response(status_code=204)
    result = dict(j)
    # 补充 voice 字段：优先查 characters.voice，否则用旁白默认嗓
    voice = None
    cid = result.get("character_id")
    if cid:
        row = con.execute("SELECT voice FROM characters WHERE id=?", (cid,)).fetchone()
        if row:
            voice = row["voice"]
    result["voice"] = voice or DEFAULT_NARRATOR_VOICE
    # 该角色若已有训练好的 LoRA → 带上 id，worker 下载后在 comfy_graph 里加载锁脸
    if cid:
        lr = con.execute(
            "SELECT id FROM loras WHERE character_id=? AND status='ready' ORDER BY id DESC LIMIT 1",
            (cid,)).fetchone()
        if lr:
            result["char_lora_id"] = lr["id"]
    return result


# ─────────────────────────── 角色 LoRA 训练 ────────────────────────────────
@router.post("/api/worker/lora-train/lease")
def lora_train_lease(body: dict, con=Depends(get_con)):
    """领一个待训练的角色 LoRA：原子置 training，返回参考图 asset id（worker 用 /api/worker/assets/{id} 下载）。"""
    row = con.execute(
        "SELECT id, name, character_id FROM loras WHERE kind='train' AND status='pending' ORDER BY id LIMIT 1"
    ).fetchone()
    if not row:
        return Response(status_code=204)
    lid = row["id"]
    con.execute("UPDATE loras SET status='training' WHERE id=?", (lid,))
    asset_ids = []
    cid = row["character_id"]
    if cid:
        c = con.execute("SELECT ref_asset_id FROM characters WHERE id=?", (cid,)).fetchone()
        if c and c["ref_asset_id"]:
            asset_ids.append(c["ref_asset_id"])
    return {"lora_id": lid, "name": row["name"], "character_id": cid, "image_asset_ids": asset_ids}


@router.post("/api/worker/loras/{lid}/train-result")
async def lora_train_result(lid: int, request: Request, file: UploadFile = File(...), con=Depends(get_con)):
    """worker 回传训练好的 .safetensors → 落盘 + 置 ready。"""
    data = await file.read()
    rel = "lora_%d.safetensors" % lid
    with open(os.path.join(request.app.state.storage.root, rel), "wb") as f:
        f.write(data)
    con.execute("UPDATE loras SET storage_path=?, size_bytes=?, status='ready' WHERE id=?",
                (rel, len(data), lid))
    return {"ok": True}


@router.post("/api/worker/loras/{lid}/train-fail")
def lora_train_fail(lid: int, body: dict, con=Depends(get_con)):
    con.execute("UPDATE loras SET status='failed' WHERE id=?", (lid,))
    return {"ok": True}


@router.get("/api/worker/loras/{lid}/file")
def lora_file(lid: int, request: Request, con=Depends(get_con)):
    """worker 下载某个 ready 的 LoRA 文件，用于生成时锁脸。"""
    l = con.execute("SELECT storage_path, status FROM loras WHERE id=?", (lid,)).fetchone()
    if not l or l["status"] != "ready" or not l["storage_path"]:
        return Response(status_code=404)
    path = os.path.join(request.app.state.storage.root, l["storage_path"])
    if not os.path.exists(path):
        return Response(status_code=404)
    return FileResponse(path, media_type="application/octet-stream")


@router.post("/api/worker/jobs/{jid}/progress")
def progress(jid: int, body: dict, con=Depends(get_con)):
    if body.get("status") == "running":
        queue.mark_running(con, jid, body.get("worker_id"))
    return {"ok": True}


@router.post("/api/worker/jobs/{jid}/result")
async def result(jid: int, request: Request, file: UploadFile = File(...),
                 duration_s: float = Form(0.0), size_bytes: int = Form(0), con=Depends(get_con)):
    data = await file.read()
    storage = request.app.state.storage
    rel = storage.save(jid, data, ext="mp4")
    queue.mark_succeeded(con, jid, result_path=rel, result_storage=storage.name,
                         duration_s=duration_s, size_bytes=size_bytes or len(data))
    st = request.app.state
    if st.settings.storage in ("r2", "both") and getattr(st, "r2", None):
        try:
            st.r2.put(rel, data, "video/mp4")
        except Exception:
            pass
    return {"ok": True, "path": rel}


@router.post("/api/worker/jobs/{jid}/fail")
def fail(jid: int, body: dict, con=Depends(get_con)):
    queue.mark_failed(con, jid, body.get("error", "unknown"))
    return {"ok": True}


@router.get("/api/worker/lipsync-queue")
def lipsync_queue(request: Request, limit: int = 20, con=Depends(get_con)):
    """返回所有已成功生成、需要对口型、但尚未对口型的镜头队列。"""
    rows = con.execute(
        "SELECT id, result_path, dialogue, character_id FROM jobs"
        " WHERE status='succeeded' AND needs_lipsync=1 AND lipsynced=0"
        " ORDER BY id LIMIT ?",
        (limit,)).fetchall()
    items = []
    for r in rows:
        video_url = "/media/" + r["result_path"] if r["result_path"] else None
        voice = None
        cid = r["character_id"]
        if cid:
            row = con.execute("SELECT voice FROM characters WHERE id=?", (cid,)).fetchone()
            if row:
                voice = row["voice"]
        items.append({
            "job_id": r["id"],
            "video_url": video_url,
            "dialogue": r["dialogue"],
            "voice": voice or DEFAULT_NARRATOR_VOICE,
        })
    # 生成是否仍在进行（有待生成/在生成的镜）——对口型 pass 据此避开打断生成
    gen = con.execute(
        "SELECT COUNT(*) c FROM jobs WHERE status IN ('pending','leased','running')").fetchone()
    return {"items": items, "generation_active": (gen["c"] if gen else 0) > 0}


@router.post("/api/worker/jobs/{jid}/lipsync-result")
async def lipsync_result(jid: int, request: Request, file: UploadFile = File(...),
                         audio: UploadFile = File(None),
                         con=Depends(get_con)):
    """接收对口型后的 mp4（覆盖原文件、置 lipsynced=1）；可选附带该镜的克隆台词音频 wav，
    存为 audio_path 供业务端按镜混音（与唇形同源，口型对得上）。"""
    data = await file.read()
    storage = request.app.state.storage
    rel = storage.save(jid, data, ext="mp4")
    st = request.app.state
    audio_rel = None
    if audio is not None:
        adata = await audio.read()
        if adata:
            audio_rel = storage.save(jid, adata, ext="wav")
    if audio_rel:
        con.execute(
            "UPDATE jobs SET result_path=?, audio_path=?, lipsynced=1, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (rel, audio_rel, jid))
    else:
        con.execute(
            "UPDATE jobs SET result_path=?, lipsynced=1, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (rel, jid))
    if st.settings.storage in ("r2", "both") and getattr(st, "r2", None):
        try:
            st.r2.put(rel, data, "video/mp4")
        except Exception:
            pass
    return {"ok": True, "path": rel, "audio": audio_rel}


@router.get("/api/worker/manifest")
def manifest(con=Depends(get_con)):
    rows = con.execute(
        "SELECT comfy_filename, category, hf_repo, hf_path, used_by FROM model_manifest WHERE enabled=1 ORDER BY id"
    ).fetchall()
    return {"models": [dict(r) for r in rows]}
