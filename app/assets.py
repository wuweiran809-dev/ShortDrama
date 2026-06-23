"""参考图（reference asset）落库与存储的统一实现。
asset_routes.upload_asset 与 改编模式(/api/adaptation) 共用，保证只有一份逻辑。"""
import os
import subprocess

from app import continuity
from app.db import insert_returning_id

# 允许的图片扩展名（与上传校验共用）
ALLOWED_EXT = ("png", "jpg", "jpeg", "webp")

_MIME_BY_EXT = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def ext_from_filename(filename, default="png"):
    """从文件名取小写扩展名；不在白名单内返回 None（由调用方决定拒绝/兜底）。"""
    fn = filename or ""
    ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else default
    return ext if ext in ALLOWED_EXT else None


def save_reference_asset(con, storage, owner_id, data, filename, *, mime=None, asset_type="reference"):
    """建一个 image asset（默认 type='reference'）：先插行拿 id → 写存储 → 回填 storage_path。
    扩展名不合法时回退 png（与旧 upload_asset 行为一致）。返回 asset_id。"""
    fn = filename or "image.png"
    ext = ext_from_filename(fn) or "png"
    if not mime:
        mime = _MIME_BY_EXT.get(ext, "image/png")
    aid = insert_returning_id(
        con,
        "INSERT INTO assets(owner_id,type,filename,storage_path,mime,size_bytes) VALUES(?,?,?,?,?,?)",
        (owner_id, asset_type, fn, "", mime, len(data)))
    rel = storage.save_asset(aid, data, ext=ext)
    con.execute("UPDATE assets SET storage_path=? WHERE id=?", (rel, aid))
    return aid


def extract_last_frame_bytes(storage, video_rel):
    """抽 video_rel(相对 storage.root) 的「末帧」PNG bytes(不建资产)；失败 None。"""
    vid_abs = os.path.join(storage.root, video_rel)
    if not os.path.exists(vid_abs):
        return None
    png_tmp = vid_abs + ".lastframe.png"
    try:
        for cmd in continuity.last_frame_cmds(vid_abs, png_tmp):
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=60)
            except Exception:
                continue
            if r.returncode == 0 and os.path.exists(png_tmp) and os.path.getsize(png_tmp) > 0:
                with open(png_tmp, "rb") as f:
                    return f.read()
    finally:
        if os.path.exists(png_tmp):
            try:
                os.remove(png_tmp)
            except Exception:
                pass
    return None


def save_last_frame_asset(con, storage, owner_id, video_rel, *, filename, asset_type="keyframe"):
    """抽 video_rel 的「末帧」→ 存成 keyframe image asset，返回 asset_id；失败 None。
    续接(剧集 continuation_pass / 专业模式 append)共用这一份。"""
    png_data = extract_last_frame_bytes(storage, video_rel)
    if not png_data:
        return None
    aid = insert_returning_id(
        con,
        "INSERT INTO assets(owner_id,type,filename,storage_path,mime,size_bytes) VALUES(?,?,?,?,?,?)",
        (owner_id, asset_type, filename, "", "image/png", len(png_data)))
    rel = storage.save_asset(aid, png_data, ext="png")
    con.execute("UPDATE assets SET storage_path=? WHERE id=?", (rel, aid))
    return aid
