"""对话式创作执行器：把 Codex 规划出的 actions 应用到 duanju 队列/系列管线。
agent 只负责"规划"(产出 actions)，真正的生成仍走 duanju 现有的持久化队列 + 拉取式 worker。"""
from app import series, queue
from app.series import frames_for


def execute_actions(con, settings, owner_id, actions):
    """逐个执行 actions，返回结果列表(供前端展示/跳转)。未知/缺参的 action 跳过。"""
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
    return results
