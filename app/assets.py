"""参考图（reference asset）落库与存储的统一实现。
asset_routes.upload_asset 与 改编模式(/api/adaptation) 共用，保证只有一份逻辑。"""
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
