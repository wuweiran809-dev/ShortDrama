"""对话式创作 API：POST /api/agent/chat —— Codex 规划 + duanju 队列执行。"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.deps import get_con, current_user
from app import director, agentchat

router = APIRouter()


class Msg(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    messages: List[Msg]


@router.post("/api/agent/chat")
def chat(body: ChatIn, request: Request, con=Depends(get_con), u=Depends(current_user)):
    msgs = [{"role": m.role, "content": m.content} for m in body.messages if (m.content or "").strip()]
    if not msgs:
        raise HTTPException(422, "empty messages")
    # 注入用户已有单镜作品，让 agent 能按 job_id 续接/重渲
    rows = con.execute(
        "SELECT id, prompt, status FROM jobs WHERE owner_id=? AND project_id IS NULL AND append_to IS NULL"
        " ORDER BY id DESC LIMIT 8", (u["id"],)).fetchall()
    context = [{"job_id": r["id"], "prompt": (r["prompt"] or "")[:80], "status": r["status"]} for r in rows]
    try:
        out = director.agent(msgs, context=context)
    except Exception as e:
        raise HTTPException(502, "agent failed: " + str(e)[:200])
    reply = out.get("reply", "") if isinstance(out, dict) else ""
    actions = out.get("actions", []) if isinstance(out, dict) else []
    results = agentchat.execute_actions(con, request.app.state.settings, request.app.state.storage, u["id"], actions)
    return {"reply": reply, "results": results}
