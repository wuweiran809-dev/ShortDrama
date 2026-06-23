import os
import random
import subprocess
import tempfile
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel

from app.deps import get_con, current_user
from app import series
from app.assets import save_reference_asset, ext_from_filename
from app.voices import VOICE_CATALOG, VOICE_CATALOG_BY_ID

router = APIRouter()


class SeriesIn(BaseModel):
    idea: str
    name: Optional[str] = None
    genre: Optional[str] = "都市情感"
    n_episodes: int = 30
    shots_per_ep: int = 14
    width: int = 480           # 14B 在单张 32G 5090 上 720p 会 OOM；生成端固定 480×832（稳定快），交付端放大到 1280 高
    height: int = 832
    shot_seconds: int = 5
    steps: int = 20          # 4→6：配合降低的 lightx2v 强度，动作更足（生成略慢）


@router.post("/api/series")
def create_series(body: SeriesIn, request: Request, con=Depends(get_con), u=Depends(current_user)):
    pid = series.create_project(con, u["id"], idea=body.idea, genre=body.genre, name=body.name,
                                width=body.width, height=body.height, shot_seconds=body.shot_seconds, steps=body.steps)
    series.start_planning(request.app.state.settings, pid, u["id"], body.idea, body.genre,
                          body.n_episodes, body.shots_per_ep, name=body.name)
    return {"id": pid, "status": "planning"}


# ---------------------------------------------------------------------------
# POST /api/adaptation —— 改编模式：上传 1-8 张参考图(角色名+性别+可选描述) + 一句想法 → 围绕这些角色生成多集短剧。
# 用户上传图直接作为各角色的 i2v 参考（不做 AI 定妆），其余流程复用 series 管线。
# ---------------------------------------------------------------------------
@router.post("/api/adaptation")
async def create_adaptation(
    request: Request,
    files: List[UploadFile] = File(...),
    names: List[str] = Form(...),
    genders: List[str] = Form(...),
    descs: List[str] = Form([]),
    idea: str = Form(...),
    name: str = Form(""),
    genre: str = Form("都市情感"),
    n_episodes: int = Form(4),
    shots_per_ep: int = Form(14),
    width: int = Form(480),
    height: int = Form(832),
    shot_seconds: int = Form(5),
    steps: int = Form(20),
    con=Depends(get_con),
    u=Depends(current_user),
):
    n = len(files)
    if not (1 <= n <= 8):
        raise HTTPException(400, "files must be between 1 and 8")
    if len(names) != n or len(genders) != n:
        raise HTTPException(400, "names/genders length must match files")
    if descs and len(descs) != n:
        raise HTTPException(400, "descs length must match files or be empty")
    descs = list(descs) + [""] * (n - len(descs))  # 补齐到 n

    clean_names = [(s or "").strip() for s in names]
    if any(not nm for nm in clean_names):
        raise HTTPException(400, "names must be non-empty")
    if len(set(clean_names)) != n:
        raise HTTPException(400, "names must be unique")
    for g in genders:
        if g not in ("male", "female", "narrator"):
            raise HTTPException(400, "gender must be male/female/narrator")

    # 落参考图 asset，逐角色拿 asset_id
    asset_ids = []
    for f in files:
        if ext_from_filename(f.filename) is None:
            raise HTTPException(400, "image ext must be png/jpg/jpeg/webp")
        data = await f.read()
        aid = save_reference_asset(con, request.app.state.storage, u["id"], data,
                                   f.filename or "image.png", mime=f.content_type)
        asset_ids.append(aid)

    pid = series.create_project(con, u["id"], idea=idea, genre=genre, name=name,
                                width=width, height=height, shot_seconds=shot_seconds, steps=steps)
    prebuilt = [
        {"name": clean_names[i], "gender": genders[i], "desc": descs[i], "asset_id": asset_ids[i]}
        for i in range(n)
    ]
    series.start_planning(request.app.state.settings, pid, u["id"], idea, genre,
                          n_episodes, shots_per_ep, prebuilt_characters=prebuilt, name=name)
    return {"id": pid, "status": "planning"}


def _project_cover_url(con, pid):
    """剧集封面 = 最早一集有静态封面的那集封面（没有则 None）。"""
    cov = con.execute(
        "SELECT cover_path FROM episodes WHERE project_id=? AND cover_path IS NOT NULL AND cover_path<>''"
        " ORDER BY episode_no LIMIT 1", (pid,)).fetchone()
    return ("/media/" + cov["cover_path"]) if cov else None


def _project_list(con, u):
    rows = (con.execute("SELECT * FROM projects ORDER BY id DESC") if u["role"] == "admin"
            else con.execute("SELECT * FROM projects WHERE owner_id=? ORDER BY id DESC", (u["id"],))).fetchall()
    out = []
    for p in rows:
        d = dict(p)
        ec = con.execute("SELECT status, COUNT(*) c FROM episodes WHERE project_id=? GROUP BY status", (p["id"],)).fetchall()
        d["episode_stats"] = {r["status"]: r["c"] for r in ec}
        d["cover_url"] = _project_cover_url(con, p["id"])
        out.append(d)
    return out


@router.get("/api/projects")
def list_projects(con=Depends(get_con), u=Depends(current_user)):
    return _project_list(con, u)


def _shot_reason(j, qpos):
    """给前端一句人话『为什么卡住/什么状态』。succeeded 返回 None（无需解释）。"""
    st = j["status"]
    if st == "failed":
        return (j["error_msg"] or "生成失败")
    if st == "blocked":
        if j["continue_prev"]:
            return "等待上一镜渲染"
        if j["character_id"]:
            return "等待角色定妆照"
        return "排队等待前置"
    if st == "pending":
        p = qpos.get(j["id"])
        return ("排队中 · 第 %d 位" % p) if p else "排队中"
    # leased/running/succeeded：状态徽章已表达，无需额外原因行
    return None


def _episode_shots(con, episode_id, qpos=None):
    """该集所有 job 按 shot_no,id 排序，返回 shots 列表。qpos: 全局 pending 排队位次表。"""
    qpos = qpos or {}
    jobs = con.execute(
        "SELECT id, shot_no, shot_summary, dialogue, speaker, character_id, status, result_path,"
        " needs_lipsync, error_msg, continue_prev"
        " FROM jobs WHERE episode_id=? ORDER BY shot_no, id",
        (episode_id,)
    ).fetchall()
    shots = []
    for j in jobs:
        rp = j["result_path"]
        shots.append({
            "job_id": j["id"],
            "shot_no": j["shot_no"],
            "summary": j["shot_summary"],
            "dialogue": j["dialogue"],
            "speaker": j["speaker"],
            "character_id": j["character_id"],
            "status": j["status"],
            "video_url": ("/media/" + rp) if rp else None,
            "needs_lipsync": j["needs_lipsync"],
            "error_msg": j["error_msg"],
            "reason": _shot_reason(j, qpos),
        })
    return shots


def _project_detail(con, pid):
    p = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        return None
    # 全局 pending 排队位次(按领取顺序)，给每个排队镜显示『第 N 位』，一次查询复用
    pend = con.execute("SELECT id FROM jobs WHERE status='pending' ORDER BY created_at, id").fetchall()
    qpos = {r["id"]: i + 1 for i, r in enumerate(pend)}
    eps = con.execute("SELECT * FROM episodes WHERE project_id=? ORDER BY episode_no", (pid,)).fetchall()
    epl = []
    for e in eps:
        d = dict(e)
        sc = con.execute("SELECT status, COUNT(*) c FROM jobs WHERE episode_id=? GROUP BY status", (e["id"],)).fetchall()
        d["shot_stats"] = {r["status"]: r["c"] for r in sc}
        d["shots"] = _episode_shots(con, e["id"], qpos)
        d["cover_url"] = ("/media/" + e["cover_path"]) if e["cover_path"] else None
        epl.append(d)
    proj = dict(p)
    proj["cover_url"] = _project_cover_url(con, pid)
    return {"project": proj, "episodes": epl}


@router.get("/api/projects/{pid}")
def project_detail(pid: int, con=Depends(get_con), u=Depends(current_user)):
    p = con.execute("SELECT owner_id FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and p["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    return _project_detail(con, pid)


# ---------------------------------------------------------------------------
# 辅助：从 job_id 查询 project owner（用于鉴权）
# ---------------------------------------------------------------------------
def _job_project_owner(con, job_id):
    """返回 (job_row, owner_id) 或 (None, None)（job 不存在）。"""
    row = con.execute(
        "SELECT j.*, p.owner_id AS project_owner_id FROM jobs j"
        " LEFT JOIN projects p ON p.id = j.project_id"
        " WHERE j.id=?",
        (job_id,)
    ).fetchone()
    if not row:
        return None, None
    return row, row["project_owner_id"]


def _assert_job_owner(u, job, owner_id):
    """如果当前用户既不是 admin 也不是项目 owner，抛 403。"""
    if u["role"] != "admin" and owner_id != u["id"]:
        raise HTTPException(403, "forbidden")


# ---------------------------------------------------------------------------
# PATCH /api/shots/{job_id}
# ---------------------------------------------------------------------------
class PatchShotIn(BaseModel):
    dialogue: Optional[str] = None
    prompt: Optional[str] = None
    speaker: Optional[str] = None


@router.patch("/api/shots/{job_id}")
def patch_shot(job_id: int, body: PatchShotIn, con=Depends(get_con), u=Depends(current_user)):
    job, owner_id = _job_project_owner(con, job_id)
    if job is None:
        raise HTTPException(404, "not found")
    _assert_job_owner(u, job, owner_id)
    if job["status"] in ("leased", "running"):
        raise HTTPException(409, "job is active, cannot edit")

    updates = {}
    if body.dialogue is not None:
        updates["dialogue"] = body.dialogue
    if body.prompt is not None:
        updates["prompt"] = body.prompt
    if body.speaker is not None:
        updates["speaker"] = body.speaker
    if not updates:
        # nothing to do, return current state
        return {"job_id": job_id, "status": job["status"],
                "dialogue": job["dialogue"], "prompt": job["prompt"], "speaker": job["speaker"]}

    set_clause = ", ".join(f"{k}=?" for k in updates)
    con.execute(
        f"UPDATE jobs SET {set_clause}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (*updates.values(), job_id)
    )
    row = con.execute("SELECT id, status, dialogue, prompt, speaker FROM jobs WHERE id=?", (job_id,)).fetchone()
    return {"job_id": row["id"], "status": row["status"],
            "dialogue": row["dialogue"], "prompt": row["prompt"], "speaker": row["speaker"]}


# ---------------------------------------------------------------------------
# POST /api/shots/{job_id}/regenerate
# ---------------------------------------------------------------------------
class RegenerateIn(BaseModel):
    seed: Optional[int] = None
    prompt: Optional[str] = None


@router.post("/api/shots/{job_id}/regenerate")
def regenerate_shot(job_id: int, body: RegenerateIn, con=Depends(get_con), u=Depends(current_user)):
    job, owner_id = _job_project_owner(con, job_id)
    if job is None:
        raise HTTPException(404, "not found")
    _assert_job_owner(u, job, owner_id)

    new_seed = body.seed if body.seed is not None else random.randint(1, 2**31 - 1)
    new_prompt = body.prompt if body.prompt is not None else job["prompt"]

    char_lora = None
    if job["character_id"] and job["needs_lipsync"]:
        char_lora = con.execute(
            "SELECT id FROM loras WHERE character_id=? AND status='ready' LIMIT 1",
            (job["character_id"],)).fetchone()

    if char_lora:
        # 角色已训练好 LoRA → 这条对话镜重渲为「真实场景 t2v + LoRA 锁脸」，
        # 丢掉正脸肖像锚定帧(input_asset_id)，让它在真实场景里演，再对口型。
        con.execute(
            """UPDATE jobs
               SET status='pending', mode='t2v', input_asset_id=NULL, continue_prev=0,
                   result_path=NULL, result_storage=NULL, lease_expires_at=NULL, worker_id=NULL,
                   seed=?, prompt=?, error_msg=NULL, retry_count=0, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (new_seed, new_prompt, job_id))
    elif job["continue_prev"]:
        # 续接镜：回到 blocked 并清掉旧首帧，让 continuation_pass 重新抽上一镜末帧接上，
        # 避免拿旧/坏的关键帧硬渲（重试续接镜的正确姿势）。
        con.execute(
            """UPDATE jobs
               SET status='blocked', result_path=NULL, result_storage=NULL,
                   lease_expires_at=NULL, worker_id=NULL, input_asset_id=NULL,
                   seed=?, prompt=?, error_msg=NULL, retry_count=0,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (new_seed, new_prompt, job_id)
        )
    else:
        con.execute(
            """UPDATE jobs
               SET status='pending', result_path=NULL, result_storage=NULL,
                   lease_expires_at=NULL, worker_id=NULL,
                   seed=?, prompt=?,
                   error_msg=NULL, retry_count=0,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (new_seed, new_prompt, job_id)
        )
    # 把所属 episode 置回 generating（让拼接循环重拼）
    if job["episode_id"]:
        con.execute(
            "UPDATE episodes SET status='generating' WHERE id=?",
            (job["episode_id"],)
        )
    return {"ok": True, "job_id": job_id}


_CANCELABLE = "('pending','blocked','leased','running')"


@router.post("/api/shots/{job_id}/cancel")
def cancel_shot(job_id: int, con=Depends(get_con), u=Depends(current_user)):
    """取消单个镜头(排队中/等待中/生成中→已取消)，避免浪费算力。已完成的不动。"""
    job, owner_id = _job_project_owner(con, job_id)
    if job is None:
        raise HTTPException(404, "not found")
    _assert_job_owner(u, job, owner_id)
    con.execute(
        f"UPDATE jobs SET status='canceled', lease_expires_at=NULL, worker_id=NULL,"
        f" updated_at=CURRENT_TIMESTAMP WHERE id=? AND status IN {_CANCELABLE}", (job_id,))
    return {"ok": True, "job_id": job_id}


@router.post("/api/projects/{pid}/cancel-queue")
def cancel_project_queue(pid: int, con=Depends(get_con), u=Depends(current_user)):
    """一键取消整个项目所有未完成镜头(含定妆照)，立刻把它们从队列里清掉。"""
    p = con.execute("SELECT owner_id FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and p["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    n = con.execute(
        f"SELECT COUNT(*) c FROM jobs WHERE project_id=? AND status IN {_CANCELABLE}", (pid,)).fetchone()["c"]
    con.execute(
        f"UPDATE jobs SET status='canceled', lease_expires_at=NULL, worker_id=NULL,"
        f" updated_at=CURRENT_TIMESTAMP WHERE project_id=? AND status IN {_CANCELABLE}", (pid,))
    return {"ok": True, "canceled": n}


@router.post("/api/episodes/{eid}/cancel-queue")
def cancel_episode_queue(eid: int, con=Depends(get_con), u=Depends(current_user)):
    """取消某一集所有未完成镜头。"""
    row = con.execute(
        "SELECT e.id, p.owner_id AS owner FROM episodes e JOIN projects p ON p.id=e.project_id WHERE e.id=?",
        (eid,)).fetchone()
    if not row:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and row["owner"] != u["id"]:
        raise HTTPException(403, "forbidden")
    n = con.execute(
        f"SELECT COUNT(*) c FROM jobs WHERE episode_id=? AND status IN {_CANCELABLE}", (eid,)).fetchone()["c"]
    con.execute(
        f"UPDATE jobs SET status='canceled', lease_expires_at=NULL, worker_id=NULL,"
        f" updated_at=CURRENT_TIMESTAMP WHERE episode_id=? AND status IN {_CANCELABLE}", (eid,))
    return {"ok": True, "canceled": n}


# ---------------------------------------------------------------------------
# GET /api/projects/{pid}/characters
# ---------------------------------------------------------------------------
def _char_photo_url(con, ref_asset_id):
    """角色定妆照/上传照的可访问 URL（ref_asset_id → asset.storage_path → /media/...）。"""
    if not ref_asset_id:
        return None
    a = con.execute("SELECT storage_path FROM assets WHERE id=?", (ref_asset_id,)).fetchone()
    return ("/media/" + a["storage_path"]) if a and a["storage_path"] else None


@router.get("/api/projects/{pid}/characters")
def list_characters(pid: int, con=Depends(get_con), u=Depends(current_user)):
    p = con.execute("SELECT owner_id FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and p["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    chars = con.execute(
        "SELECT * FROM characters WHERE project_id=? ORDER BY id", (pid,)
    ).fetchall()
    out = []
    for c in chars:
        d = dict(c)
        d["photo_url"] = _char_photo_url(con, d.get("ref_asset_id"))
        out.append(d)
    return out


@router.post("/api/characters/{cid}/photo")
async def set_character_photo(cid: int, request: Request, file: UploadFile = File(...),
                              con=Depends(get_con), u=Depends(current_user)):
    """给角色上传/更换定妆照 → 落 asset → 设 ref_asset_id（后续该角色对话镜用此图做 i2v 参考）。"""
    row = con.execute(
        "SELECT c.id, p.owner_id AS owner FROM characters c"
        " JOIN projects p ON p.id = c.project_id WHERE c.id=?", (cid,)).fetchone()
    if not row:
        raise HTTPException(404, "character not found")
    if u["role"] != "admin" and row["owner"] != u["id"]:
        raise HTTPException(403, "forbidden")
    if ext_from_filename(file.filename) is None:
        raise HTTPException(400, "image ext must be png/jpg/jpeg/webp")
    data = await file.read()
    aid = save_reference_asset(con, request.app.state.storage, u["id"], data,
                               file.filename or "char.png", mime=file.content_type)
    con.execute("UPDATE characters SET ref_asset_id=? WHERE id=?", (aid, cid))
    return {"ok": True, "ref_asset_id": aid, "photo_url": _char_photo_url(con, aid)}


# ---------------------------------------------------------------------------
# POST /api/projects/{pid}/characters
# ---------------------------------------------------------------------------
class CreateCharacterIn(BaseModel):
    name: str
    gender: str
    voice: Optional[str] = None
    visual_desc: Optional[str] = None


@router.post("/api/projects/{pid}/characters", status_code=201)
def create_character(pid: int, body: CreateCharacterIn, con=Depends(get_con), u=Depends(current_user)):
    p = con.execute("SELECT owner_id FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "project not found")
    if u["role"] != "admin" and p["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")

    if body.gender not in ("male", "female", "narrator"):
        raise HTTPException(422, "gender must be male/female/narrator")

    # 如果没指定 voice，按 gender 给 VOICE_POOL 默认值
    voice = body.voice
    if voice is None:
        pool = series.VOICE_POOL.get(body.gender) or series.VOICE_POOL["narrator"]
        voice = pool[0]

    from app.db import insert_returning_id
    cid = insert_returning_id(
        con,
        "INSERT INTO characters(project_id, name, gender, voice, visual_desc) VALUES(?,?,?,?,?)",
        (pid, body.name, body.gender, voice, body.visual_desc),
    )
    row = con.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
    return dict(row)


# ---------------------------------------------------------------------------
# PATCH /api/characters/{cid}
# ---------------------------------------------------------------------------
class PatchCharacterIn(BaseModel):
    voice: Optional[str] = None
    visual_desc: Optional[str] = None
    gender: Optional[str] = None


@router.patch("/api/characters/{cid}")
def patch_character(cid: int, body: PatchCharacterIn, con=Depends(get_con), u=Depends(current_user)):
    ch = con.execute(
        "SELECT c.*, p.owner_id AS project_owner_id FROM characters c"
        " JOIN projects p ON p.id = c.project_id WHERE c.id=?",
        (cid,)
    ).fetchone()
    if not ch:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and ch["project_owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")

    updates = {}
    if body.voice is not None:
        updates["voice"] = body.voice
    if body.visual_desc is not None:
        updates["visual_desc"] = body.visual_desc
    if body.gender is not None:
        if body.gender not in ("male", "female", "narrator"):
            raise HTTPException(422, "gender must be male/female/narrator")
        updates["gender"] = body.gender
    if updates:
        set_clause = ", ".join(f"{k}=?" for k in updates)
        con.execute(
            f"UPDATE characters SET {set_clause} WHERE id=?",
            (*updates.values(), cid)
        )
    row = con.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
    return dict(row)


# ---------------------------------------------------------------------------
# DELETE /api/characters/{cid}
# ---------------------------------------------------------------------------
@router.delete("/api/characters/{cid}", status_code=204)
def delete_character(cid: int, con=Depends(get_con), u=Depends(current_user)):
    ch = con.execute(
        "SELECT c.*, p.owner_id AS project_owner_id FROM characters c"
        " JOIN projects p ON p.id = c.project_id WHERE c.id=?",
        (cid,)
    ).fetchone()
    if not ch:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and ch["project_owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    con.execute("DELETE FROM characters WHERE id=?", (cid,))


# ---------------------------------------------------------------------------
# GET /api/voices
# ---------------------------------------------------------------------------
@router.get("/api/voices")
def list_voices(u=Depends(current_user)):
    return VOICE_CATALOG


# ---------------------------------------------------------------------------
# GET /api/voices/{voice_id}/preview
# ---------------------------------------------------------------------------
_PREVIEW_TEXT = "你好，这是配音试听效果。"


@router.get("/api/voices/{voice_id}/preview")
def preview_voice(voice_id: str, request: Request, u=Depends(current_user)):
    if voice_id not in VOICE_CATALOG_BY_ID:
        raise HTTPException(404, "voice not found")

    # 音色库克隆嗓：直接回放真人参考样本（/data/previews/<id>.mp3，由 Pod 同步）
    try:
        previews = os.path.join(os.path.dirname(request.app.state.storage.root), "previews")
        sample = os.path.join(previews, voice_id + ".mp3")
        if os.path.exists(sample) and os.path.getsize(sample) > 0:
            return Response(content=open(sample, "rb").read(), media_type="audio/mpeg")
    except Exception:
        pass

    # 旧 edge-tts 嗓音：实时合成试听句
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        outpath = f.name

    try:
        r = subprocess.run(
            ["python", "-m", "edge_tts", "--voice", voice_id,
             "--text", _PREVIEW_TEXT, "--write-media", outpath],
            capture_output=True, timeout=120,
        )
        if r.returncode != 0 or not os.path.exists(outpath) or os.path.getsize(outpath) == 0:
            raise HTTPException(502, "TTS synthesis failed")
        data = open(outpath, "rb").read()
    finally:
        try:
            os.unlink(outpath)
        except OSError:
            pass

    return Response(content=data, media_type="audio/mpeg")
