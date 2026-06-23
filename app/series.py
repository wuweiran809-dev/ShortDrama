"""系列编排（项目→集→镜头任务）+ ffmpeg 自动拼接。
规划在后台线程跑（自带连接）；拼接由 app lifespan 定时任务调用。"""
import os
import shutil
import subprocess
import threading

from app import queue, director, voices, continuity
from app.config import get_settings
from app.db import connect, insert_returning_id


def frames_for(seconds):
    f = int(seconds) * 16 + 1          # Wan 16fps
    f = min(max(f, 5), 81)             # 单段 ≤ ~5s
    return ((f - 1) // 4) * 4 + 1      # length 必须 4n+1


def create_project(con, owner_id, *, idea, genre, name=None, width=480, height=832, shot_seconds=5, steps=20):
    proj_name = (name or "").strip() or (idea[:40] if idea else "") or "未命名"
    return insert_returning_id(
        con,
        "INSERT INTO projects(owner_id,name,idea,genre,status,width,height,shot_seconds,steps) VALUES(?,?,?,?,?,?,?,?,?)",
        (owner_id, proj_name, idea, genre, "planning", width, height, shot_seconds, steps))


def _spread(pool, n):
    """从 pool 中取 n 个音高分散的音色（首尾均匀采样），保证同性别角色音色差异最大。"""
    if not pool:
        return []
    if n <= 1:
        return [pool[len(pool) // 2]]
    return [pool[round(i * (len(pool) - 1) / (n - 1))] for i in range(n)]


def _persist_characters(con, project_id, character_bible, ref_map=None):
    """落 character_bible 到 characters 表，按 gender 从音色库分配「音高分散」的克隆音色，
    保证同性别多角色音色尽量不同。返回 name→character_id 映射。
    ref_map（可选）：name→asset_id，命中的角色直接预设 ref_asset_id（改编模式：用户上传图当 i2v 参考，跳过 AI 定妆）。"""
    pools = voices.pools_by_gender()
    # 先按性别分组，确定每组要几个 → 在池里均匀取色
    groups = {"male": [], "female": [], "narrator": []}
    for ch in character_bible:
        name = (ch.get("name") or "").strip()
        if not name:
            continue
        g = ch.get("gender") if ch.get("gender") in groups else "narrator"
        groups[g].append((name, ch))
    name_to_id = {}
    for g, members in groups.items():
        picks = _spread(pools.get(g) or pools["narrator"], len(members))
        for idx, (name, ch) in enumerate(members):
            voice = picks[idx % len(picks)] if picks else "zh-CN-YunjianNeural"
            cid = insert_returning_id(
                con,
                "INSERT INTO characters(project_id,name,gender,voice,visual_desc) VALUES(?,?,?,?,?)",
                (project_id, name, g, voice, ch.get("desc", "")))
            name_to_id[name] = cid
            if ref_map and name in ref_map:
                con.execute("UPDATE characters SET ref_asset_id=? WHERE id=?", (ref_map[name], cid))
    return name_to_id


def _augment_idea_with_roster(idea, prebuilt):
    """改编模式：把用户上传的角色花名册注入 idea，让导演围绕这些角色编故事。"""
    def _g(gender):
        return "女" if gender == "female" else "男" if gender == "male" else "旁白"
    roster = "、".join(
        f"{c['name']}({_g(c.get('gender'))}{'，' + c['desc'] if c.get('desc') else ''})"
        for c in prebuilt)
    return "主要角色：" + roster + "。\n剧情：" + idea


def plan_project(db_url, project_id, owner_id, idea, genre, n_episodes, shots_per_ep,
                 prebuilt_characters=None, name=None):
    """后台线程：写系列大纲 → 落角色表 → 逐集分镜 → 建镜头任务（含台词/配音字段）。自带连接。
    prebuilt_characters（可选，改编模式）：[{name,gender,desc,asset_id}]，用户上传图直接当 i2v 参考，
    跳过 AI 定妆；为空时行为与原版逐字节一致。"""
    con = connect(db_url)
    try:
        prebuilt = prebuilt_characters or []
        ref_map = {c["name"]: c["asset_id"] for c in prebuilt}

        proj = con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        width, height = proj["width"], proj["height"]
        shot_seconds, steps = proj["shot_seconds"], proj["steps"]
        length = frames_for(shot_seconds)

        # 改编模式：把用户角色注入 idea，让故事围绕他们展开
        gen_idea = _augment_idea_with_roster(idea, prebuilt) if prebuilt else idea
        ser = director.gen_series(gen_idea, genre, n_episodes)

        if prebuilt:
            # 合并 bible：用户角色优先，再追加导演返回的「额外角色」（名字不在 ref_map 里的）
            bible = [{"name": c["name"], "gender": c.get("gender"), "desc": c.get("desc", "")} for c in prebuilt]
            for ch in ser.get("character_bible", []):
                if (ch.get("name") or "").strip() not in ref_map:
                    bible.append(ch)
        else:
            bible = ser.get("character_bible", [])

        # 用户在创作时填了剧集名就保留它，否则用 AI 生成的标题
        final_name = (name or "").strip() or (ser.get("title", "") or "")[:80] or proj["name"]
        con.execute("UPDATE projects SET name=?, logline=?, status='generating' WHERE id=?",
                    (final_name, ser.get("logline", ""), project_id))

        # 落角色表，建 name→id 映射（ref_map 命中的角色预设 ref_asset_id）
        char_id_map = _persist_characters(con, project_id, bible, ref_map=ref_map or None)

        # 改编模式：查回每个角色的 ref_asset_id，算出哪些是「用户图角色」（跳过定妆 + 对话镜直接 pending）
        cid_ref: dict = {}
        if ref_map:
            for row in con.execute("SELECT id, ref_asset_id FROM characters WHERE project_id=?",
                                   (project_id,)).fetchall():
                cid_ref[row["id"]] = row["ref_asset_id"]
        user_cids = {cid for name, cid in char_id_map.items() if name in ref_map}

        # 五期-5a：每个角色建一个定妆肖像任务（t2v, is_portrait=1, episode_id=None, shot_no=0）
        char_visual: dict = {}  # character_id → visual_desc
        for ch in bible:
            name = (ch.get("name") or "").strip()
            cid = char_id_map.get(name)
            if not cid:
                continue
            if cid in user_cids:
                continue  # 改编模式：用户图角色不做 AI 定妆
            vdesc = (ch.get("desc") or "").strip()
            char_visual[cid] = vdesc
            # 角色锚定帧：用电影感「中景」而非证件照式正脸大头，避免对话镜全是怼脸说话。
            # 仍保留清晰可见的脸(三七分朝向镜头)供 LatentSync 对口型。
            portrait_prompt = (
                f"cinematic film still, medium shot from the waist up, three-quarter angle facing camera, "
                f"detailed expressive face, natural confident pose, cinematic environment, "
                f"dramatic lighting, shallow depth of field, photorealistic, high detail, {vdesc}"
            ).strip(", ")
            queue.create_job(
                con, owner_id, mode="t2v", is_portrait=1, character_id=cid,
                project_id=project_id, episode_id=None, shot_no=0,
                prompt=portrait_prompt, width=width, height=height, length=length, steps=steps,
                status="pending")

        for ep in ser.get("episodes", []):
            eid = insert_returning_id(
                con,
                "INSERT INTO episodes(project_id,episode_no,title,synopsis,cliffhanger,status) VALUES(?,?,?,?,?,?)",
                (project_id, ep.get("episode_no"), ep.get("title"), ep.get("synopsis"), ep.get("cliffhanger"), "planning"))
            try:
                sp = director.gen_shotplan(ep.get("synopsis", ""), bible, shots_per_ep, mode="t2v", seconds=shot_seconds)
                shots = sp.get("shots", [])
                cont_flags = continuity.shot_continue_flags(shots)  # 每镜是否末帧续接（第1镜恒False，仅action镜）
                for k, sh in enumerate(shots, 1):
                    dialogue = sh.get("dialogue") or ""
                    speaker = sh.get("speaker") or ""
                    shot_type = sh.get("shot_type") or "action"
                    character_id = char_id_map.get(speaker)  # None if not found / 旁白
                    needs_lipsync = 1 if shot_type == "talking" and dialogue else 0
                    cont = cont_flags[k - 1]
                    # 改编模式：用户图角色已有 ref_asset_id → 对话镜直接 pending + input_asset_id
                    user_ref = cid_ref.get(character_id) if character_id in user_cids else None
                    # 五期-5a：对话镜用 i2v+blocked，等定妆肖像完成后解锁
                    if shot_type == "talking" and dialogue and character_id:
                        lora_ready = con.execute(
                            "SELECT 1 FROM loras WHERE character_id=? AND status='ready' LIMIT 1",
                            (character_id,)).fetchone()
                        if lora_ready:
                            # 角色已有 LoRA → 真实场景 t2v + 锁脸 + 对口型，不用肖像锚定，避免怼脸说话
                            queue.create_job(
                                con, owner_id, mode="t2v", character_id=character_id, needs_lipsync=1,
                                status="pending",
                                prompt=sh.get("prompt", ""), width=width, height=height, length=length, steps=steps,
                                project_id=project_id, episode_id=eid, shot_no=k, shot_summary=sh.get("summary"),
                                dialogue=dialogue, speaker=speaker)
                        elif user_ref is not None:
                            queue.create_job(
                                con, owner_id, mode="i2v", character_id=character_id, needs_lipsync=1,
                                status="pending", input_asset_id=user_ref,
                                prompt=sh.get("prompt", ""), width=width, height=height, length=length, steps=steps,
                                project_id=project_id, episode_id=eid, shot_no=k, shot_summary=sh.get("summary"),
                                dialogue=dialogue, speaker=speaker)
                        else:
                            queue.create_job(
                                con, owner_id, mode="i2v", character_id=character_id, needs_lipsync=1,
                                status="blocked", input_asset_id=None,
                                prompt=sh.get("prompt", ""), width=width, height=height, length=length, steps=steps,
                                project_id=project_id, episode_id=eid, shot_no=k, shot_summary=sh.get("summary"),
                                dialogue=dialogue, speaker=speaker)
                    elif cont:
                        # 续接动作镜：i2v + blocked，等上一镜出片后由 continuation_pass 抽末帧解锁
                        queue.create_job(
                            con, owner_id, mode="i2v", status="blocked", input_asset_id=None, continue_prev=1,
                            prompt=sh.get("prompt", ""), width=width, height=height, length=length, steps=steps,
                            project_id=project_id, episode_id=eid, shot_no=k, shot_summary=sh.get("summary"),
                            dialogue=dialogue, speaker=speaker, character_id=character_id, needs_lipsync=needs_lipsync)
                    else:
                        queue.create_job(
                            con, owner_id, mode="t2v",
                            prompt=sh.get("prompt", ""), width=width, height=height, length=length, steps=steps,
                            project_id=project_id, episode_id=eid, shot_no=k, shot_summary=sh.get("summary"),
                            dialogue=dialogue, speaker=speaker, character_id=character_id, needs_lipsync=needs_lipsync)
                con.execute("UPDATE episodes SET n_shots=?, status='generating' WHERE id=?", (len(shots), eid))
            except Exception:
                con.execute("UPDATE episodes SET status='failed' WHERE id=?", (eid,))
    except Exception:
        con.execute("UPDATE projects SET status='failed' WHERE id=?", (project_id,))
    finally:
        con.close()


def start_planning(settings, project_id, owner_id, idea, genre, n_episodes, shots_per_ep,
                   prebuilt_characters=None, name=None):
    t = threading.Thread(target=plan_project,
                         args=(settings.db_path, project_id, owner_id, idea, genre, n_episodes, shots_per_ep,
                               prebuilt_characters, name),
                         daemon=True)
    t.start()


def _ffmpeg_concat(root, shot_files, outpath):
    listfile = outpath + ".list.txt"
    with open(listfile, "w") as f:
        for p in shot_files:
            f.write("file '%s'\n" % os.path.join(root, p))
    try:
        r = subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile, "-c", "copy", outpath],
                           capture_output=True)
        if r.returncode != 0 or not os.path.exists(outpath) or os.path.getsize(outpath) == 0:
            subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "24", outpath], capture_output=True)
    finally:
        if os.path.exists(listfile):
            os.remove(listfile)
    return os.path.exists(outpath) and os.path.getsize(outpath) > 0


def _ffmpeg_stitch_continuity(root, specs, outpath, fps=24):
    """带续接消缝的拼接：续接镜(dedup=True)去掉重复首帧（其首帧≈上一镜末帧，否则接缝卡1帧），
    统一帧率后 concat。specs=[(result_path, dedup_bool)]，按播放顺序。失败回退纯硬拼。"""
    flags = [bool(d) for _, d in specs]
    fg, outlabel = continuity.build_stitch_filtergraph(flags, fps=fps)
    if not fg:
        return False
    cmd = ["ffmpeg", "-y"]
    for p, _ in specs:
        cmd += ["-i", os.path.join(root, p)]
    cmd += ["-filter_complex", fg, "-map", outlabel,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), outpath]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600)
    except Exception:
        pass
    if os.path.exists(outpath) and os.path.getsize(outpath) > 0:
        return True
    return _ffmpeg_concat(root, [p for p, _ in specs], outpath)


def stitch_ready_episodes(con, storage):
    """把所有镜头已终态(无 pending/leased/running)且至少 1 个成功的集，按序拼成 ep_<id>.mp4。"""
    eps = con.execute("SELECT * FROM episodes WHERE status='generating'").fetchall()
    stitched = 0
    for ep in eps:
        rows = con.execute("SELECT status, COUNT(*) c FROM jobs WHERE episode_id=? GROUP BY status", (ep["id"],)).fetchall()
        st = {r["status"]: r["c"] for r in rows}
        if sum(st.values()) == 0:
            continue
        if st.get("pending", 0) + st.get("leased", 0) + st.get("running", 0) + st.get("blocked", 0) > 0:
            continue  # 还在生成（blocked 视为未终态，等定妆肖像解锁后才拼）
        # 四期：对话镜未完成对口型，等待 lipsync pass 结束后才拼
        pending_lipsync = con.execute(
            "SELECT COUNT(*) c FROM jobs WHERE episode_id=? AND status='succeeded'"
            " AND needs_lipsync=1 AND lipsynced=0",
            (ep["id"],)).fetchone()["c"]
        if pending_lipsync > 0:
            continue  # 等对口型 pass 完成
        if st.get("succeeded", 0) == 0:
            con.execute("UPDATE episodes SET status='failed' WHERE id=?", (ep["id"],))
            continue
        shots = con.execute(
            "SELECT result_path, continue_prev FROM jobs WHERE episode_id=? AND status='succeeded' AND result_path IS NOT NULL ORDER BY shot_no, id",
            (ep["id"],)).fetchall()
        outname = "ep_%d.mp4" % ep["id"]
        outpath = os.path.join(storage.root, outname)
        specs = [(s["result_path"], bool(s["continue_prev"])) for s in shots]
        has_cont = any(d for _, d in specs)
        # 有续接镜 → 消缝拼接(去重复首帧)；否则走原快速 -c copy 硬拼
        ok = (_ffmpeg_stitch_continuity(storage.root, specs, outpath) if has_cont
              else _ffmpeg_concat(storage.root, [p for p, _ in specs], outpath))
        if ok:
            con.execute("UPDATE episodes SET status='done', video_path=? WHERE id=?", (outname, ep["id"]))
            stitched += 1
    # 项目全集完成则标记 done
    for proj in con.execute("SELECT id FROM projects WHERE status='generating'").fetchall():
        cnt = con.execute("SELECT COUNT(*) c FROM episodes WHERE project_id=? AND status NOT IN ('done','failed')", (proj["id"],)).fetchone()["c"]
        tot = con.execute("SELECT COUNT(*) c FROM episodes WHERE project_id=?", (proj["id"],)).fetchone()["c"]
        if tot > 0 and cnt == 0:
            con.execute("UPDATE projects SET status='done' WHERE id=?", (proj["id"],))
    return stitched


TTS_VOICE = os.environ.get("DUANJU_TTS_VOICE", "zh-CN-XiaoxiaoNeural")
VOICE_POOL = voices.pools_by_gender()                     # 音色库克隆嗓(按性别,音高排序)


def _tts(voice, text, outpath):
    try:
        r = subprocess.run(["python", "-m", "edge_tts", "--voice", voice, "--text", text, "--write-media", outpath],
                           capture_output=True, timeout=120)
        return r.returncode == 0 and os.path.exists(outpath) and os.path.getsize(outpath) > 0
    except Exception:
        return False


# 整集兜底路径在业务端跑 edge-tts，不能克隆，故用 edge 嗓池（而非音色库克隆 id）
_EDGE_POOL = {
    "female": ["zh-CN-XiaoxiaoNeural", "zh-CN-XiaoyiNeural"],
    "male": ["zh-CN-YunxiNeural", "zh-CN-YunyangNeural"],
    "narrator": ["zh-CN-YunjianNeural"],
}


def _dialogue_clips(tmpdir, ep, shots, seconds):
    """整集台词脚本兜底路径：导演写角色台词脚本 → 逐句按角色性别分配男女声配音 → 返回按序 mp3 片段；失败回退单声旁白。"""
    try:
        lines = director.gen_dialogue(ep["synopsis"] or "", [], seconds) or []
    except Exception:
        lines = []
    clips, assign, cnt = [], {}, {"female": 0, "male": 0, "narrator": 0}
    for i, ln in enumerate(lines):
        text = (ln.get("text") or "").strip()
        if not text:
            continue
        g = ln.get("gender") if ln.get("gender") in _EDGE_POOL else "narrator"
        spk = ln.get("speaker") or g
        if spk not in assign:                             # 同一角色固定一个嗓
            assign[spk] = _EDGE_POOL[g][cnt[g] % len(_EDGE_POOL[g])]
            cnt[g] += 1
        clip = os.path.join(tmpdir, "l%03d.mp3" % i)
        if _tts(assign[spk], text, clip):
            clips.append(clip)
    if clips:
        return clips
    summaries = [s["shot_summary"] for s in shots if s["shot_summary"]]      # 回退：单声旁白
    try:
        narration = (director.gen_narration(ep["synopsis"] or "", summaries, seconds) or "").strip()
    except Exception:
        narration = (ep["synopsis"] or "").strip()
    clip = os.path.join(tmpdir, "narr.mp3")
    if narration and _tts(TTS_VOICE, narration, clip):
        return [clip]
    return []


_SHOT_DURATION = 3.4   # 单镜默认时长(秒)，用于静音占位


def _silence_clip(tmpdir, index, duration=_SHOT_DURATION):
    """生成一段静音 mp3，用于无台词镜头占位，保证音画对齐。"""
    outpath = os.path.join(tmpdir, "sil%04d.mp3" % index)
    try:
        r = subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-t", str(duration),
             "-i", "anullsrc=r=24000:cl=mono", outpath],
            capture_output=True, timeout=30)
        return outpath if (r.returncode == 0 and os.path.exists(outpath)
                           and os.path.getsize(outpath) > 0) else None
    except Exception:
        return None


def _probe_dur(path, default=5.0):
    """ffprobe 取媒体时长(秒)，失败回退 default。"""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path], capture_output=True, text=True, timeout=30)
        d = float((r.stdout or "").strip())
        return d if d > 0 else default
    except Exception:
        return default


def _fit_clip(tmpdir, i, src_audio, dur):
    """把 src_audio 裁/补静音到恰好 dur 秒，统一成 24kHz 单声道 wav；src_audio=None 则纯静音。
    返回 clip 路径或 None。"""
    out = os.path.join(tmpdir, "shot%04d.wav" % i)
    try:
        if src_audio and os.path.exists(src_audio):
            cmd = ["ffmpeg", "-y", "-i", src_audio, "-af", "apad", "-t", "%.3f" % dur,
                   "-ar", "24000", "-ac", "1", out]
        else:
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-t", "%.3f" % dur,
                   "-i", "anullsrc=r=24000:cl=mono", out]
        r = subprocess.run(cmd, capture_output=True, timeout=120)
        return out if (r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0) else None
    except Exception:
        return None


def _per_shot_clips(con, storage, tmpdir, ep):
    """逐镜配音：对话镜用 Pod 回传的同源克隆音频(audio_path)，裁/补到该镜视频时长(口型对得上)；
    无音频的对话镜用 character voice 边缘 TTS 兜底；无台词镜插等长静音。每段精确对齐镜头时长，无漂移。
    返回 (clips, has_any_dialogue)。"""
    shots = con.execute(
        "SELECT shot_no, dialogue, speaker, character_id, result_path, audio_path FROM jobs"
        " WHERE episode_id=? AND status='succeeded'"
        " ORDER BY shot_no, id", (ep["id"],)).fetchall()

    char_voice: dict = {}
    for row in con.execute("SELECT id, voice, gender FROM characters WHERE project_id=?",
                           (ep["project_id"],)).fetchall():
        char_voice[row["id"]] = (row["voice"], row["gender"])

    clips = []
    has_any_dialogue = False
    assign: dict = {}

    for i, sh in enumerate(shots):
        vid = os.path.join(storage.root, sh["result_path"]) if sh["result_path"] else None
        dur = _probe_dur(vid) if vid else _SHOT_DURATION
        dialogue = (sh["dialogue"] or "").strip()

        if not dialogue:
            clip = _fit_clip(tmpdir, i, None, dur)             # 静音占位
            if clip:
                clips.append(clip)
            continue

        has_any_dialogue = True
        # 首选：Pod 回传的同源克隆音频(与唇形一致)
        src = None
        if sh["audio_path"]:
            cand = os.path.join(storage.root, sh["audio_path"])
            if os.path.exists(cand):
                src = cand
        if src:
            clip = _fit_clip(tmpdir, i, src, dur)
        else:
            # 兜底：无回传音频时用 character voice 边缘 TTS（voicebank 嗓走旁白边缘嗓）
            voice = None
            if sh["character_id"] and sh["character_id"] in char_voice:
                voice = char_voice[sh["character_id"]][0]
            if not voice or not voice.startswith("zh-"):
                spk = (sh["speaker"] or "").strip() or ("_shot%d" % i)
                voice = assign.setdefault(spk, VOICE_POOL["narrator"][0])
            raw = os.path.join(tmpdir, "raw%04d.mp3" % i)
            clip = _fit_clip(tmpdir, i, raw, dur) if _tts(voice, dialogue, raw) else _fit_clip(tmpdir, i, None, dur)
        if clip:
            clips.append(clip)

    return clips, has_any_dialogue


def add_audio(con, storage, ep):
    """给一集配上逐镜台词配音（优先）或整集台词脚本（兜底），放大到1280并覆盖原文件。"""
    if not ep["video_path"]:
        return False
    vid = os.path.join(storage.root, ep["video_path"])
    if not os.path.exists(vid):
        return False

    # 查询 shot_summary 供兜底路径使用
    fallback_shots = con.execute(
        "SELECT shot_summary FROM jobs WHERE episode_id=? AND status='succeeded' ORDER BY shot_no, id",
        (ep["id"],)).fetchall()
    n_shots = len(fallback_shots)
    seconds = max(30, int(n_shots * _SHOT_DURATION))

    tmpdir, track, out = vid + ".dlg", vid + ".aud.m4a", vid + ".out.mp4"
    try:
        os.makedirs(tmpdir, exist_ok=True)

        # 优先路径：逐镜台词配音（Pod 同源克隆音频，按镜对齐）
        clips, has_any_dialogue = _per_shot_clips(con, storage, tmpdir, ep)

        if not has_any_dialogue or not clips:
            # 兜底：整集台词脚本（保留旧逻辑 _dialogue_clips）
            clips = _dialogue_clips(tmpdir, ep, fallback_shots, seconds)

        if not clips:
            return False

        listf = os.path.join(tmpdir, "list.txt")
        with open(listf, "w") as f:
            for c in clips:
                f.write("file '%s'\n" % c)
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listf, "-c:a", "aac", track],
                       capture_output=True, timeout=240)
        if not (os.path.exists(track) and os.path.getsize(track) > 0):
            return False
        # 放大到 1280 高(lanczos) + 配上对白音轨(pad 到视频长，-shortest 裁齐)
        subprocess.run(["ffmpeg", "-y", "-i", vid, "-i", track,
                        "-filter_complex", "[0:v]scale=-2:1280:flags=lanczos[v];[1:a]apad[a]",
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                        "-c:a", "aac", "-shortest", out],
                       capture_output=True, timeout=900)
        ok = os.path.exists(out) and os.path.getsize(out) > 0
        if ok:
            os.replace(out, vid)                          # 覆盖（video_path 不变）
            con.execute("UPDATE episodes SET has_audio=1 WHERE id=?", (ep["id"],))
        return ok
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
        for f in (track, out):
            if os.path.exists(f):
                try:
                    os.remove(f)
                except Exception:
                    pass


def portrait_pass(con, storage):
    """五期-5a：处理定妆肖像任务成功/失败后解锁对话镜。
    - succeeded portrait → ffmpeg 抽帧 → 建 asset → 设 ref_asset_id → 解锁对话镜(i2v pending)
    - failed portrait → 对话镜回退 t2v pending（无锁脸兜底）
    """
    from app.db import insert_returning_id as _insert_id

    # ── 成功路径 ──────────────────────────────────────────────────────────────
    done_portraits = con.execute(
        """SELECT j.id, j.result_path, j.character_id
           FROM jobs j
           JOIN characters c ON c.id = j.character_id
           WHERE j.is_portrait=1 AND j.status='succeeded'
             AND j.result_path IS NOT NULL
             AND c.ref_asset_id IS NULL""").fetchall()

    for row in done_portraits:
        jid = row["id"]
        result_path = row["result_path"]
        cid = row["character_id"]
        if not result_path:
            continue
        vid_abs = os.path.join(storage.root, result_path)
        if not os.path.exists(vid_abs):
            continue

        # 抽第 1 帧为 png
        png_tmp = vid_abs + ".portrait.png"
        try:
            r = subprocess.run(
                ["ffmpeg", "-y", "-i", vid_abs, "-frames:v", "1", png_tmp],
                capture_output=True, timeout=60)
            if r.returncode != 0 or not os.path.exists(png_tmp) or os.path.getsize(png_tmp) == 0:
                continue
            with open(png_tmp, "rb") as f:
                png_data = f.read()
        except Exception:
            continue
        finally:
            if os.path.exists(png_tmp):
                try:
                    os.remove(png_tmp)
                except Exception:
                    pass

        # 建 asset（复用 asset_routes 同款逻辑）
        try:
            # owner_id = job 的 owner
            owner_row = con.execute("SELECT owner_id FROM jobs WHERE id=?", (jid,)).fetchone()
            owner_id = owner_row["owner_id"] if owner_row else 1
            fn = f"portrait_char{cid}.png"
            aid = _insert_id(
                con,
                "INSERT INTO assets(owner_id,type,filename,storage_path,mime,size_bytes) VALUES(?,?,?,?,?,?)",
                (owner_id, "reference", fn, "", "image/png", len(png_data)))
            rel = storage.save_asset(aid, png_data, ext="png")
            con.execute("UPDATE assets SET storage_path=? WHERE id=?", (rel, aid))

            # 设 character.ref_asset_id
            con.execute("UPDATE characters SET ref_asset_id=? WHERE id=?", (aid, cid))

            # 解锁对话镜：blocked → pending，带上 input_asset_id（不动续接镜 continue_prev=1，那由 continuation_pass 解锁）
            con.execute(
                "UPDATE jobs SET status='pending', input_asset_id=? WHERE character_id=? AND status='blocked' AND continue_prev=0",
                (aid, cid))
        except Exception:
            pass

    # ── 失败/取消兜底 ─────────────────────────────────────────────────────────
    # 定妆照进入终态但非成功(失败/取消) → 对话镜不能永远 blocked，回退 t2v
    failed_portraits = con.execute(
        """SELECT DISTINCT j.character_id
           FROM jobs j
           WHERE j.is_portrait=1 AND j.status IN ('failed','canceled')
             AND j.character_id IS NOT NULL""").fetchall()

    for row in failed_portraits:
        cid = row["character_id"]
        # 只有 character 还没 ref_asset_id（即还没被成功路径处理）时才回退
        ch = con.execute("SELECT ref_asset_id FROM characters WHERE id=?", (cid,)).fetchone()
        if ch and ch["ref_asset_id"] is not None:
            continue  # 成功路径已处理，跳过
        # 该角色若还有定妆照在跑/排队，先等它，别过早回退丢锁脸
        inflight = con.execute(
            "SELECT COUNT(*) c FROM jobs WHERE is_portrait=1 AND character_id=?"
            " AND status IN ('pending','leased','running','blocked')", (cid,)).fetchone()["c"]
        if inflight:
            continue
        # 回退为普通 t2v（无锁脸但不卡死）
        con.execute(
            "UPDATE jobs SET status='pending', mode='t2v' WHERE character_id=? AND status='blocked' AND continue_prev=0",
            (cid,))


def _last_frame_asset(con, storage, owner_id, eid, k, video_rel):
    """抽 video_rel 的「末帧」→ 存为 keyframe asset（薄封装，实现见 app.assets.save_last_frame_asset）。"""
    from app.assets import save_last_frame_asset
    return save_last_frame_asset(con, storage, owner_id, video_rel,
                                 filename="cont_ep%d_shot%d.png" % (eid, k))


def _run_head_video(con, eid, k):
    """回溯本续接段链头(continue_prev=0)，返回 (链头成功产物路径, 本镜距链头步数)。"""
    j = k - 1
    head_path, head_shot = None, j
    while j >= 0:
        row = con.execute(
            "SELECT continue_prev, result_path, status FROM jobs"
            " WHERE episode_id=? AND shot_no=? ORDER BY id LIMIT 1", (eid, j)).fetchone()
        if not row:
            break
        if row["status"] == "succeeded" and row["result_path"]:
            head_path, head_shot = row["result_path"], j
        if not row["continue_prev"]:
            break
        j -= 1
    return head_path, (k - head_shot)


def continuation_pass(con, storage):
    """末帧续接解锁：把 continue_prev=1 的 blocked 镜，在「上一镜」(同集 shot_no-1) 成功后，
    抽其末帧 → 建 keyframe asset → 设 input_asset_id 并解锁为 i2v pending（worker 直接拿它当首帧）。
    上一镜失败 → 本镜回退 t2v pending 作新链头，避免死锁。
    （天然串行：本镜必须等上一镜出片后才解锁渲染。）"""
    try:
        reanchor_every = int(get_settings().continuity_reanchor_every)
    except Exception:
        reanchor_every = 0

    blocked = con.execute(
        "SELECT id, owner_id, episode_id, shot_no FROM jobs"
        " WHERE continue_prev=1 AND status='blocked' AND episode_id IS NOT NULL AND shot_no IS NOT NULL"
        " ORDER BY episode_id, shot_no, id").fetchall()

    for job in blocked:
        eid, k = job["episode_id"], job["shot_no"]
        # 选「上一镜」：有成功版优先(重渲后旧的可能被取消)，否则取最新一条判断 wait/回退
        prev = con.execute(
            "SELECT status, result_path FROM jobs WHERE episode_id=? AND shot_no=?"
            " ORDER BY (CASE WHEN status='succeeded' THEN 0 ELSE 1 END), id DESC LIMIT 1",
            (eid, k - 1)).fetchone()
        if not prev:
            con.execute("UPDATE jobs SET status='pending', mode='t2v', continue_prev=0 WHERE id=?", (job["id"],))
            continue
        if prev["status"] != "succeeded":
            if prev["status"] not in ("pending", "leased", "running", "blocked"):
                # 上一镜进入终态但非成功(失败/取消/已合并等) → 断链，本镜成为新 t2v 链头，避免永远等
                con.execute("UPDATE jobs SET status='pending', mode='t2v', continue_prev=0 WHERE id=?", (job["id"],))
            continue  # 上一镜还在跑/排队 → 下轮再处理
        src = prev["result_path"]
        if reanchor_every and reanchor_every > 0:               # 长链每 N 步回锚链头帧抗漂移
            head_path, pos = _run_head_video(con, eid, k)
            if continuity.should_reanchor(pos, reanchor_every) and head_path:
                src = head_path
        if not src:
            continue
        aid = _last_frame_asset(con, storage, job["owner_id"], eid, k, src)
        if aid is None:
            continue
        con.execute(
            "UPDATE jobs SET status='pending', mode='i2v', input_asset_id=? WHERE id=? AND status='blocked'",
            (aid, job["id"]))


def add_audio_pass(con, storage, limit=3):
    eps = con.execute(
        """SELECT * FROM episodes WHERE status='done' AND video_path IS NOT NULL
           AND (has_audio IS NULL OR has_audio=0) ORDER BY episode_no LIMIT ?""", (limit,)).fetchall()
    n = 0
    for ep in eps:
        try:
            if add_audio(con, storage, ep):
                n += 1
        except Exception:
            pass
    return n


def _extract_cover(video_abs, out_abs, at=1.0):
    """从成片抽 1 帧静态封面（默认第 1s；失败回退首帧）。"""
    for args in (["-ss", str(at), "-i", video_abs], ["-i", video_abs]):
        try:
            r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + args
                               + ["-frames:v", "1", "-q:v", "3", out_abs],
                               capture_output=True, timeout=60)
            if r.returncode == 0 and os.path.exists(out_abs) and os.path.getsize(out_abs) > 0:
                return True
        except Exception:
            continue
    return False


def cover_pass(con, storage):
    """给已完成的集抽一帧静态封面 ep_<id>_cover.jpg（存 cover_path，供首页剧集封面墙用）。幂等：只处理缺封面的。"""
    eps = con.execute(
        "SELECT id, video_path FROM episodes WHERE status='done' AND video_path IS NOT NULL"
        " AND (cover_path IS NULL OR cover_path='')").fetchall()
    n = 0
    for e in eps:
        vid_abs = os.path.join(storage.root, e["video_path"])
        if not os.path.exists(vid_abs):
            continue
        cover_rel = "ep_%d_cover.jpg" % e["id"]
        if _extract_cover(vid_abs, os.path.join(storage.root, cover_rel)):
            con.execute("UPDATE episodes SET cover_path=? WHERE id=?", (cover_rel, e["id"]))
            n += 1
    return n
