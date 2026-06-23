from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.deps import get_con, current_user, require_admin

router = APIRouter()


@router.get("/api/presets")
def list_presets(con=Depends(get_con), u=Depends(current_user)):
    return [dict(r) for r in con.execute("SELECT * FROM presets ORDER BY id").fetchall()]


class PresetIn(BaseModel):
    name: str
    mode: str
    width: int
    height: int
    length: int
    steps: int
    default_prompt: Optional[str] = ""
    default_negative: Optional[str] = ""
    description: Optional[str] = ""


@router.post("/api/presets")
def create_preset(body: PresetIn, con=Depends(get_con), u=Depends(require_admin)):
    if body.mode not in ("t2v", "i2v"):
        raise HTTPException(422, "mode must be t2v|i2v")
    try:
        con.execute(
            """INSERT INTO presets(name,mode,width,height,length,steps,default_prompt,default_negative,description,created_by)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (body.name, body.mode, body.width, body.height, body.length, body.steps,
             body.default_prompt, body.default_negative, body.description, u["id"]))
    except Exception:
        raise HTTPException(409, "preset name exists")
    return {"ok": True}


@router.delete("/api/presets/{pid}")
def delete_preset(pid: int, con=Depends(get_con), _=Depends(require_admin)):
    con.execute("DELETE FROM presets WHERE id=?", (pid,))
    return {"ok": True}
