"""对话式创作执行器：把 Codex 规划出的 actions 应用到 duanju 队列/系列管线。
agent 只负责"规划"(产出 actions)，真正的生成仍走 duanju 现有的持久化队列 + 拉取式 worker。"""
import random

from app import series, queue
from app.series import frames_for


def execute_actions(con, settings, storage, owner_id, actions):
    """逐个执行 actions，返回结果列表(供前端展示/跳转)。仅本人作品；缺参/越权跳过。"""
    results = []
    for a in (actions or []):
        t = (a or {}).get("type")
        if t == "create_series":
            idea = (a.get("idea") or "").strip()
            if not idea:
                continue
            genre = (a.get("genre") or "都市情感").strip()
            n_ep = max(1, int(a.get("n_episodes") or 4))
            spe = max(1, int(a.get("shots_per_ep") or 36))
            pid = series.create_project(con, owner_id, idea=idea, genre=genre)
            series.start_planning(settings, pid, owner_id, idea, genre, n_ep, spe)
            results.append({"type": "series", "project_id": pid, "title": idea[:40], "n_episodes": n_ep})

        elif t == "create_shot":
            prompt = (a.get("prompt") or "").strip()
            if not prompt:
                continue
            secs = max(1, int(a.get("seconds") or 5))
            jid = queue.create_job(con, owner_id, mode="t2v", prompt=prompt,
                                   width=720, height=1280, length=frames_for(secs), steps=20)
            results.append({"type": "shot", "job_id": jid})

        elif t == "regenerate_shot":
            jid = a.get("job_id")
            if not jid:
                continue
            j = con.execute("SELECT owner_id, episode_id, prompt FROM jobs WHERE id=?", (jid,)).fetchone()
            if not j or j["owner_id"] != owner_id:
                continue
            new_prompt = (a.get("prompt") or "").strip() or (j["prompt"] or "")
            con.execute(
                """UPDATE jobs SET status='pending', result_path=NULL, result_storage=NULL,
                   lease_expires_at=NULL, worker_id=NULL, seed=?, prompt=?, error_msg=NULL, retry_count=0,
                   updated_at=CURRENT_TIMESTAMP WHERE id=? AND owner_id=?""",
                (random.randint(1, 2**31 - 1), new_prompt, jid, owner_id))
            if j["episode_id"]:
                con.execute("UPDATE episodes SET status='generating' WHERE id=?", (j["episode_id"],))
            results.append({"type": "regenerate", "job_id": jid})

        elif t == "continue_clip":
            jid = a.get("job_id")
            prompt = (a.get("prompt") or "").strip()
            if not jid or not prompt:
                continue
            j = con.execute(
                "SELECT owner_id, status, result_path, width, height, length, steps FROM jobs WHERE id=?",
                (jid,)).fetchone()
            if not j or j["owner_id"] != owner_id or j["status"] != "succeeded" or not j["result_path"]:
                continue
            busy = con.execute(
                "SELECT COUNT(*) c FROM jobs WHERE append_to=? AND status IN ('pending','leased','running','succeeded')",
                (jid,)).fetchone()["c"]
            if busy:
                results.append({"type": "continue", "job_id": jid, "skipped": "已有进行中的续接"})
                continue
            from app.assets import save_last_frame_asset
            aid = save_last_frame_asset(con, storage, owner_id, j["result_path"], filename="cont_job%d.png" % jid)
            if aid is None:
                continue
            queue.create_job(con, owner_id, mode="i2v", prompt=prompt,
                             width=j["width"], height=j["height"], length=j["length"], steps=j["steps"],
                             input_asset_id=aid, append_to=jid,
                             dialogue=(a.get("dialogue") or "").strip() or None,
                             voice=(a.get("voice") or "").strip() or None)
            results.append({"type": "continue", "job_id": jid})
    return results
