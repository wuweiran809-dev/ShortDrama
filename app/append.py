"""专业模式「原片增长」续接：把已生成的续接段拼回源片 + 原子替换 + 留撤销快照 + (可选)配音。

因为 GPU 是拉取式 worker，续接是异步的：续接段是一个普通 i2v 任务(append_to=源任务)，
worker 生成后由 append_pass 把它接到源片尾部（去重复首帧）并原子替换源文件；
源任务存一份 undo_path 快照供「撤销续接」。续接段处理完置 status='merged'。

P3 配音：续接段可带一句台词(dialogue)+音色(voice)，合并时业务侧用 edge-tts 配音，
按"原片时长"为偏移混到成片上；原有音轨(来自快照)一并保留，多次配音续接会累积。
"""
import os
import shutil
import subprocess

from app import continuity

DEFAULT_VOICE = "zh-CN-YunjianNeural"


def _concat_grow(root, base_rel, seg_rel, out_abs, fps=24):
    """把续接段 seg(去掉重复首帧) 接到 base 之后 → out_abs(纯视频)。返回是否成功。"""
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


def _has_audio(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a",
                            "-show_entries", "stream=index", "-of", "csv=p=0", path],
                           capture_output=True, text=True, timeout=30)
        return bool((r.stdout or "").strip())
    except Exception:
        return False


def _extract_audio(src_abs, out_abs):
    try:
        r = subprocess.run(["ffmpeg", "-y", "-i", src_abs, "-vn", "-ac", "2", "-ar", "44100", out_abs],
                           capture_output=True, timeout=120)
        return r.returncode == 0 and os.path.exists(out_abs) and os.path.getsize(out_abs) > 0
    except Exception:
        return False


def _mux_audio(video_abs, tracks, out_abs):
    """tracks=[(offset_sec, audio_path)] → 按偏移混到 video 上 → out_abs(视频流 copy)。返回是否成功。"""
    tracks = [(o, p) for o, p in tracks if p and os.path.exists(p)]
    if not tracks:
        return False
    cmd = ["ffmpeg", "-y", "-i", video_abs]
    for _, p in tracks:
        cmd += ["-i", p]
    if len(tracks) == 1:
        ms = int(max(0.0, tracks[0][0]) * 1000)
        fc = "[1:a]adelay=%d|%d[aout]" % (ms, ms)
    else:
        delays = []
        for i, (off, _) in enumerate(tracks):
            ms = int(max(0.0, off) * 1000)
            delays.append("[%d:a]adelay=%d|%d[a%d]" % (i + 1, ms, ms, i))
        fc = (";".join(delays) + ";" + "".join("[a%d]" % i for i in range(len(tracks)))
              + "amix=inputs=%d:normalize=0[aout]" % len(tracks))
    cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", out_abs]
    try:
        subprocess.run(cmd, capture_output=True, timeout=300)
    except Exception:
        pass
    return os.path.exists(out_abs) and os.path.getsize(out_abs) > 0


def _build_final(root, base_abs, snap_abs, seg, grown_abs):
    """把"原有音轨(来自快照 snap)"+"本段台词(可选)"混到 grown 上；无音轨则原样返回 grown。
    返回最终视频的绝对路径 + 需清理的临时文件列表。"""
    line = (seg["dialogue"] or "").strip() if seg["dialogue"] else ""
    tracks, tmp = [], []
    base_for_audio = snap_abs if (snap_abs and os.path.exists(snap_abs)) else base_abs
    if _has_audio(base_for_audio):
        ba = base_abs + ".baseaudio.wav"
        if _extract_audio(base_for_audio, ba):
            tracks.append((0.0, ba)); tmp.append(ba)
    if line:
        from app.series import _tts, _probe_dur
        lm = base_abs + ".line.mp3"
        voice = (seg["voice"] or "").strip() or DEFAULT_VOICE
        if _tts(voice, line, lm):
            tracks.append((_probe_dur(base_for_audio), lm)); tmp.append(lm)
    if not tracks:
        return grown_abs, tmp
    muxed = base_abs + ".muxed.mp4"
    if _mux_audio(grown_abs, tracks, muxed):
        return muxed, tmp + [grown_abs]   # grown 不再需要
    return grown_abs, tmp


def append_pass(con, storage):
    """合并已生成的续接段：seg(append_to=src, status='succeeded') → 拼回 src 视频(原子替换, 可配音)，
    src.undo_path 存旧版快照；seg 置 status='merged'。返回合并数。"""
    segs = con.execute(
        "SELECT id, append_to, result_path, dialogue, voice FROM jobs"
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
        grown_abs = base_abs + ".grow.mp4"
        if not _concat_grow(storage.root, base_rel, seg_rel, grown_abs):
            try:
                if os.path.exists(grown_abs):
                    os.remove(grown_abs)
            except Exception:
                pass
            con.execute("UPDATE jobs SET status='merged', error_msg='append concat failed' WHERE id=?", (seg["id"],))
            continue
        # 旧版快照供撤销（单层文件名，直接写 root）
        undo_rel = "job_%d_undo.mp4" % src["id"]
        snap_abs = os.path.join(storage.root, undo_rel)
        try:
            shutil.copyfile(base_abs, snap_abs)
        except Exception:
            undo_rel, snap_abs = None, None
        # 配音 + 保留原有音轨
        final_abs, tmp_files = _build_final(storage.root, base_abs, snap_abs, seg, grown_abs)
        os.replace(final_abs, base_abs)  # 原子替换，result_path 不变
        for f in tmp_files:
            try:
                if os.path.exists(f):
                    os.remove(f)
            except Exception:
                pass
        con.execute("UPDATE jobs SET undo_path=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (undo_rel, src["id"]))
        con.execute("UPDATE jobs SET status='merged' WHERE id=?", (seg["id"],))
        n += 1
    return n
