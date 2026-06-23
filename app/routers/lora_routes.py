"""LoRA 管理：导入(上传 .safetensors)/列表/下载/删除/训练(排队)。文件存 storage.root。"""
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.deps import get_con, current_user
from app.db import insert_returning_id

router = APIRouter()

_ALLOWED = (".safetensors", ".pt", ".ckpt")


def _check_project(con, u, pid):
    p = con.execute("SELECT owner_id FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "project not found")
    if u["role"] != "admin" and p["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")


def _own_lora(con, u, lid):
    l = con.execute("SELECT * FROM loras WHERE id=?", (lid,)).fetchone()
    if not l:
        raise HTTPException(404, "not found")
    if u["role"] != "admin" and l["owner_id"] != u["id"]:
        raise HTTPException(403, "forbidden")
    return l


@router.get("/api/projects/{pid}/loras")
def list_loras(pid: int, con=Depends(get_con), u=Depends(current_user)):
    _check_project(con, u, pid)
    rows = con.execute(
        "SELECT id, name, kind, status, size_bytes, character_id, created_at FROM loras"
        " WHERE project_id=? ORDER BY id DESC", (pid,)).fetchall()
    return [dict(r) for r in rows]


@router.post("/api/projects/{pid}/loras", status_code=201)
async def import_lora(pid: int, request: Request, file: UploadFile = File(...), name: str = Form(""),
                      con=Depends(get_con), u=Depends(current_user)):
    _check_project(con, u, pid)
    fn = file.filename or "lora.safetensors"
    if not fn.lower().endswith(_ALLOWED):
        raise HTTPException(400, "需 .safetensors / .pt / .ckpt 文件")
    data = await file.read()
    if not data:
        raise HTTPException(400, "空文件")
    lname = (name or "").strip() or os.path.splitext(os.path.basename(fn))[0]
    lid = insert_returning_id(
        con, "INSERT INTO loras(owner_id,project_id,name,kind,status,size_bytes) VALUES(?,?,?,?,?,?)",
        (u["id"], pid, lname, "import", "uploading", len(data)))
    rel = "lora_%d.safetensors" % lid
    with open(os.path.join(request.app.state.storage.root, rel), "wb") as f:
        f.write(data)
    con.execute("UPDATE loras SET storage_path=?, status='ready' WHERE id=?", (rel, lid))
    return {"id": lid, "name": lname, "kind": "import", "status": "ready", "size_bytes": len(data)}


@router.get("/api/loras/{lid}/download")
def download_lora(lid: int, request: Request, con=Depends(get_con), u=Depends(current_user)):
    l = _own_lora(con, u, lid)
    if l["status"] != "ready" or not l["storage_path"]:
        raise HTTPException(400, "not ready")
    path = os.path.join(request.app.state.storage.root, l["storage_path"])
    if not os.path.exists(path):
        raise HTTPException(404, "file missing")
    return FileResponse(path, filename=(l["name"] or "lora") + ".safetensors",
                        media_type="application/octet-stream")


@router.delete("/api/loras/{lid}", status_code=204)
def delete_lora(lid: int, request: Request, con=Depends(get_con), u=Depends(current_user)):
    l = _own_lora(con, u, lid)
    if l["storage_path"]:
        try:
            request.app.state.storage.delete(l["storage_path"])
        except Exception:
            pass
    con.execute("DELETE FROM loras WHERE id=?", (lid,))


class TrainIn(BaseModel):
    name: str
    character_id: Optional[int] = None


@router.post("/api/projects/{pid}/loras/train", status_code=201)
def train_lora(pid: int, body: TrainIn, con=Depends(get_con), u=Depends(current_user)):
    """排队一个 LoRA 训练请求(实际训练需 GPU 训练管线，后续接入；先建记录占位)。"""
    _check_project(con, u, pid)
    name = (body.name or "").strip() or "训练LoRA"
    lid = insert_returning_id(
        con, "INSERT INTO loras(owner_id,project_id,name,kind,status,character_id) VALUES(?,?,?,?,?,?)",
        (u["id"], pid, name, "train", "pending", body.character_id))
    return {"id": lid, "name": name, "kind": "train", "status": "pending"}
