import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from pydantic import BaseModel, field_validator, model_validator

from app.deps import get_con, current_user, require_admin
from app import queue
from app.auth import create_user, get_user

router = APIRouter()


class JobIn(BaseModel):
    mode: str
    prompt: str
    width: int
    height: int
    length: int
    steps: int
    negative_prompt: Optional[str] = None
    preset_name: Optional[str] = None
    seed: int = 0
    input_asset_id: Optional[int] = None

    @field_validator("mode")
    @classmethod
    def _mode(cls, v):
        if v not in ("t2v", "i2v"):
            raise ValueError("mode must be t2v|i2v")
        return v

    @field_validator("width", "height")
    @classmethod
    def _dim(cls, v):
        if v % 16 != 0 or v <= 0:
            raise ValueError("width/height must be positive multiple of 16")
        return v

    @field_validator("length")
    @classmethod
    def _len(cls, v):
        if v < 1 or (v - 1) % 4 != 0:
            raise ValueError("length must be 4n+1")
        return v

    @field_validator("steps")
    @classmethod
    def _steps(cls, v):
        if not (1 <= v <= 60):
            raise ValueError("steps 1..60")
        return v

    @model_validator(mode="after")
    def _i2v_needs_image(self):
        if self.mode == "i2v" and not self.input_asset_id:
            raise ValueError("i2v requires input_asset_id")
        return self


def _row(j):
    return dict(j)


@router.post("/api/jobs")
def create(body: JobIn, con=Depends(get_con), u=Depends(current_user)):
    if body.input_asset_id:
        a = con.execute("SELECT owner_id FROM assets WHERE id=?", (body.input_asset_id,)).fetchone()
        if not a:
            raise HTTPException(422, "input asset not found")
        if u["role"] != "admin" and a["owner_id"] != u["id"]:
            raise HTTPException(403, "asset not yours")
    jid = queue.create_job(
        con, u["id"], mode=body.mode, prompt=body.prompt,
        width=body.width, height=body.height, length=body.length, steps=body.steps,
        negative_prompt=body.negative_prompt, preset_name=body.preset_name, seed=body.seed,
        input_asset_id=body.input_asset_id)
    return {"id": jid}


@router.get("/api/jobs")
def list_jobs(standalone: bool = False, limit: int = 60, con=Depends(get_con), u=Depends(current_user)):
    """作品库列表。standalone=1 只返回独立单镜创作（project_id 为空，排除剧集镜头）；limit 限量防卡。"""
    where, params = [], []
    if u["role"] != "admin":
        where.append("owner_id=?"); params.append(u["id"])
    if standalone:
        where.append("project_id IS NULL")
        where.append("append_to IS NULL")   # 续接段不单独成卡
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    limit = max(1, min(int(limit), 200))
    rows = con.execute(f"SELECT * FROM jobs{clause} ORDER BY id DESC LIMIT ?", (*params, limit)).fetchall()
    out = []
    for r in rows:
        d = _row(r)
        d["can_undo"] = bool(r["undo_path"])
        d["appending"] = con.execute(
            "SELECT COUNT(*) c FROM jobs WHERE append_to=? AND status IN ('pending','leased','running','succeeded')",
            (r["id"],)).fetchone()["c"] > 0
        out.append(d)
    return out


@router.get("/api/jobs/{jid}")
def detail(jid: int, con=Depends(get_con), u=Depends(current_user)):
    j = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and j["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    return _row(j)


@router.post("/api/jobs/{jid}/retry")
def retry(jid: int, con=Depends(get_con), u=Depends(current_user)):
    j = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and j["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    queue.retry(con, jid)
    return {"ok": True}


@router.post("/api/jobs/{jid}/publish-r2")
def publish_r2(jid: int, request: Request, con=Depends(get_con), u=Depends(current_user)):
    j = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and j["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    if j["status"] != "succeeded" or not j["result_path"]:
        raise HTTPException(400, "no result to publish")
    r2 = request.app.state.r2
    if not r2:
        raise HTTPException(400, "R2 not configured")
    data = request.app.state.storage.read(j["result_path"])
    r2.put(j["result_path"], data, "video/mp4")
    return {"ok": True, "r2_key": j["result_path"], "url": r2.url(j["result_path"])}


# ---- 专业模式「原片增长」续接 ----
class AppendIn(BaseModel):
    prompt: str
    dialogue: Optional[str] = None   # 续接段台词(可选)，业务侧 edge-tts 配音
    voice: Optional[str] = None      # edge-tts 音色名(如 zh-CN-YunjianNeural)
    seconds: Optional[int] = None
    steps: Optional[int] = None
    seed: int = 0


@router.post("/api/jobs/{jid}/append")
def append_clip(jid: int, body: AppendIn, request: Request, con=Depends(get_con), u=Depends(current_user)):
    """从一个成片续接：抽末帧→建 keyframe 资产→建一个 i2v 续接段(append_to=jid)；
    段生成完后由 append_pass 拼回本片(原子替换)。同一片同时只允许一个进行中的续接。"""
    j = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and j["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    if j["status"] != "succeeded" or not j["result_path"]:
        raise HTTPException(400, "no finished clip to continue")
    if not (body.prompt or "").strip():
        raise HTTPException(422, "prompt required")
    busy = con.execute(
        "SELECT COUNT(*) c FROM jobs WHERE append_to=? AND status IN ('pending','leased','running','succeeded')",
        (jid,)).fetchone()["c"]
    if busy:
        raise HTTPException(409, "a continuation is already in progress")
    from app.assets import save_last_frame_asset
    from app.series import frames_for
    aid = save_last_frame_asset(con, request.app.state.storage, j["owner_id"], j["result_path"],
                                filename="cont_job%d.png" % jid)
    if aid is None:
        raise HTTPException(422, "failed to extract last frame")
    length = frames_for(body.seconds) if body.seconds else j["length"]
    seg = queue.create_job(
        con, j["owner_id"], mode="i2v", prompt=body.prompt.strip(),
        width=j["width"], height=j["height"], length=length, steps=body.steps or j["steps"],
        seed=body.seed, input_asset_id=aid, append_to=jid,
        dialogue=(body.dialogue or "").strip() or None, voice=(body.voice or "").strip() or None)
    return {"segment_id": seg, "source_id": jid}


@router.post("/api/jobs/{jid}/undo-append")
def undo_append(jid: int, request: Request, con=Depends(get_con), u=Depends(current_user)):
    """撤销上一次续接：把源片恢复到续接前的快照(单级撤销)。"""
    j = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and j["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    if not j["undo_path"] or not j["result_path"]:
        raise HTTPException(400, "nothing to undo")
    storage = request.app.state.storage
    undo_abs = os.path.join(storage.root, j["undo_path"])
    if not os.path.exists(undo_abs):
        con.execute("UPDATE jobs SET undo_path=NULL WHERE id=?", (jid,))
        raise HTTPException(400, "undo snapshot missing")
    os.replace(undo_abs, os.path.join(storage.root, j["result_path"]))
    con.execute("UPDATE jobs SET undo_path=NULL, updated_at=CURRENT_TIMESTAMP WHERE id=?", (jid,))
    return {"ok": True}


@router.post("/api/jobs/{jid}/suggest-prompt")
def suggest_prompt(jid: int, request: Request, con=Depends(get_con), u=Depends(current_user)):
    """让 AI 看着本片末帧，建议一句续接提示词(可编辑)。"""
    j = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and j["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    if j["status"] != "succeeded" or not j["result_path"]:
        raise HTTPException(400, "no finished clip")
    from app.assets import extract_last_frame_bytes
    from app import director
    png = extract_last_frame_bytes(request.app.state.storage, j["result_path"])
    if not png:
        raise HTTPException(422, "failed to extract last frame")
    try:
        suggestion = director.suggest_continuation(png, j["prompt"] or "")
    except Exception as e:
        raise HTTPException(502, "suggest failed: " + str(e)[:200])
    return {"prompt": suggestion}


class UserIn(BaseModel):
    username: str
    password: str
    role: str = "user"


@router.post("/api/users")
def add_user(body: UserIn, con=Depends(get_con), _=Depends(require_admin)):
    if get_user(con, body.username):
        raise HTTPException(409, "exists")
    if body.role not in ("admin", "user"):
        raise HTTPException(422, "bad role")
    create_user(con, body.username, body.password, body.role)
    return {"ok": True}


@router.get("/api/users")
def list_users(con=Depends(get_con), _=Depends(require_admin)):
    return [{"id": r["id"], "username": r["username"], "role": r["role"], "is_active": r["is_active"]}
            for r in con.execute("SELECT * FROM users ORDER BY id").fetchall()]


@router.post("/api/users/{uid}/disable")
def disable_user(uid: int, con=Depends(get_con), admin=Depends(require_admin)):
    if uid == admin["id"]:
        raise HTTPException(400, "cannot disable self")
    con.execute("UPDATE users SET is_active=0 WHERE id=?", (uid,))
    return {"ok": True}


@router.get("/api/workers")
def list_workers(con=Depends(get_con), _=Depends(require_admin)):
    return [dict(r) for r in con.execute("SELECT * FROM workers ORDER BY last_heartbeat_at DESC").fetchall()]


# ---- HTML 页面（服务端渲染）----
def _tmpl(request):
    return request.app.state.templates


def _u_or_redirect(request):
    try:
        return current_user(request)
    except Exception:
        return None


# 旧 Jinja 页面(/、/login、/submit、/workers、/users、/presets、/jobs/{id})已由 React SPA 接管，
# 统一走 main.py 的 catch-all 返回 index.html；此处只保留媒体文件服务与上方的 /api/* 接口。


@router.get("/media/{rel}")
def media(rel: str, request: Request, con=Depends(get_con)):
    if not _u_or_redirect(request):
        raise HTTPException(401)
    storage = request.app.state.storage
    if not storage.exists(rel):
        raise HTTPException(404)
    return FileResponse(os.path.join(storage.root, rel))
