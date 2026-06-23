"""专业模式「原片增长」续接：把已生成的续接段拼回源片 + 原子替换 + 留撤销快照。

因为 GPU 是拉取式 worker，续接是异步的：续接段是一个普通 i2v 任务(append_to=源任务)，
worker 生成后由 append_pass 把它接到源片尾部（去重复首帧）并原子替换源文件；
源任务存一份 undo_path 快照供「撤销续接」。续接段处理完置 status='merged'（不再出现在作品库、不再重复处理）。
"""
import os
import shutil
import subprocess

from app import continuity


def _concat_grow(root, base_rel, seg_rel, out_abs, fps=24):
    """把续接段 seg(去掉重复首帧) 接到 base 之后 → out_abs。返回是否成功。"""
    base_abs = os.path.join(root, base_rel)
    seg_abs = os.path.join(root, seg_rel)
    fg, outlabel = continuity.build_stitch_filtergraph([False, True], fps=fps)  # base不去帧, seg去首帧
    cmd = ["ffmpeg", "-y", "-i", base_abs, "-i", seg_abs,
           "-filter_complex", fg, "-map", outlabel,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), out_abs]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600)
    except Exception:
        pass
    return os.path.exists(out_abs) and os.path.getsize(out_abs) > 0


def append_pass(con, storage):
    """合并已生成的续接段：seg(append_to=src, status='succeeded') → 拼回 src 视频(原子替换)，
    src.undo_path 存旧版快照；seg 置 status='merged'。返回合并数。"""
    segs = con.execute(
        "SELECT id, append_to, result_path FROM jobs"
        " WHERE append_to IS NOT NULL AND status='succeeded' AND result_path IS NOT NULL"
        " ORDER BY id").fetchall()
    n = 0
    for seg in segs:
        src = con.execute("SELECT id, status, result_path FROM jobs WHERE id=?", (seg["append_to"],)).fetchone()
        seg_rel = seg["result_path"]
        seg_ok = seg_rel and os.path.exists(os.path.join(storage.root, seg_rel))
        if (not src or src["status"] != "succeeded" or not src["result_path"]
                or not os.path.exists(os.path.join(storage.root, src["result_path"])) or not seg_ok):
            con.execute("UPDATE jobs SET status='merged' WHERE id=?", (seg["id"],))  # 源丢失/段无产物 → 丢弃
            continue
        base_rel = src["result_path"]
        base_abs = os.path.join(storage.root, base_rel)
        tmp_abs = base_abs + ".grow.mp4"
        if not _concat_grow(storage.root, base_rel, seg_rel, tmp_abs):
            try:
                if os.path.exists(tmp_abs):
                    os.remove(tmp_abs)
            except Exception:
                pass
            con.execute("UPDATE jobs SET status='merged', error_msg='append concat failed' WHERE id=?", (seg["id"],))
            continue
        # 旧版快照供撤销（单层文件名，直接写 root）
        undo_rel = "job_%d_undo.mp4" % src["id"]
        try:
            shutil.copyfile(base_abs, os.path.join(storage.root, undo_rel))
        except Exception:
            undo_rel = None
        os.replace(tmp_abs, base_abs)  # 原子替换，result_path 不变
        con.execute("UPDATE jobs SET undo_path=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (undo_rel, src["id"]))
        con.execute("UPDATE jobs SET status='merged' WHERE id=?", (seg["id"],))
        n += 1
    return n
