import os

from fastapi import APIRouter, Depends, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse

from app.deps import get_con, current_user, require_worker
from app.assets import save_reference_asset, ALLOWED_EXT as _ALLOWED_EXT

router = APIRouter()


@router.post("/api/assets")
async def upload_asset(request: Request, file: UploadFile = File(...), type: str = Form("reference"),
                       con=Depends(get_con), u=Depends(current_user)):
    if type not in ("keyframe", "reference"):
        raise HTTPException(422, "type must be keyframe|reference")
    data = await file.read()
    fn = file.filename or "image.png"
    aid = save_reference_asset(con, request.app.state.storage, u["id"], data, fn,
                               mime=file.content_type, asset_type=type)
    return {"id": aid, "filename": fn, "type": type}


@router.get("/api/assets")
def list_assets(con=Depends(get_con), u=Depends(current_user)):
    rows = (con.execute("SELECT * FROM assets ORDER BY id DESC") if u["role"] == "admin"
            else con.execute("SELECT * FROM assets WHERE owner_id=? ORDER BY id DESC", (u["id"],))).fetchall()
    return [dict(r) for r in rows]


@router.get("/api/worker/assets/{aid}", dependencies=[Depends(require_worker)])
def worker_get_asset(aid: int, request: Request, con=Depends(get_con)):
    a = con.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
    if not a:
        raise HTTPException(404, "asset not found")
    storage = request.app.state.storage
    if not a["storage_path"] or not storage.exists(a["storage_path"]):
        raise HTTPException(404, "asset file missing")
    return FileResponse(os.path.join(storage.root, a["storage_path"]))
