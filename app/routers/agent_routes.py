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
    try:
        out = director.agent(msgs)
    except Exception as e:
        raise HTTPException(502, "agent failed: " + str(e)[:200])
    reply = out.get("reply", "") if isinstance(out, dict) else ""
    actions = out.get("actions", []) if isinstance(out, dict) else []
    results = agentchat.execute_actions(con, request.app.state.settings, u["id"], actions)
    return {"reply": reply, "results": results}
