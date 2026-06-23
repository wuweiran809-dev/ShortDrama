"""对话式创作 API：Codex 规划 + duanju 队列执行 + 会话持久化 + SSE 流式。"""
import asyncio
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.deps import get_con, current_user
from app.db import connect, insert_returning_id
from app import director, agentchat

router = APIRouter()


class Msg(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    messages: List[Msg]


def _ctx(con, owner_id):
    rows = con.execute(
        "SELECT id, prompt, status FROM jobs WHERE owner_id=? AND project_id IS NULL AND append_to IS NULL"
        " ORDER BY id DESC LIMIT 8", (owner_id,)).fetchall()
    return [{"job_id": r["id"], "prompt": (r["prompt"] or "")[:80], "status": r["status"]} for r in rows]


def _save(con, owner_id, role, content, results=None):
    insert_returning_id(
        con, "INSERT INTO agent_messages(owner_id,role,content,results) VALUES(?,?,?,?)",
        (owner_id, role, content or "", json.dumps(results, ensure_ascii=False) if results else None))


def _run_turn(settings, storage, owner_id, msgs):
    """阻塞执行一回合：取上下文 → Codex 规划 → 执行 actions → 持久化。返回 (reply, results)。"""
    con = connect(settings.db_path)
    try:
        _save(con, owner_id, "user", msgs[-1]["content"])  # 先存用户这句，即便后面失败也不丢
        out = director.agent(msgs, context=_ctx(con, owner_id))
        reply = out.get("reply", "") if isinstance(out, dict) else ""
        actions = out.get("actions", []) if isinstance(out, dict) else []
        results = agentchat.execute_actions(con, settings, storage, owner_id, actions)
        _save(con, owner_id, "assistant", reply, results)
        return reply, results
    finally:
        con.close()


@router.get("/api/agent/history")
def history(con=Depends(get_con), u=Depends(current_user)):
    rows = con.execute(
        "SELECT role, content, results FROM agent_messages WHERE owner_id=? ORDER BY id DESC LIMIT 60",
        (u["id"],)).fetchall()
    out = []
    for r in reversed(rows):
        m = {"role": r["role"], "content": r["content"]}
        if r["results"]:
            try:
                m["results"] = json.loads(r["results"])
            except Exception:
                pass
        out.append(m)
    return out


@router.delete("/api/agent/history")
def clear_history(con=Depends(get_con), u=Depends(current_user)):
    con.execute("DELETE FROM agent_messages WHERE owner_id=?", (u["id"],))
    return {"ok": True}


@router.post("/api/agent/chat")
def chat(body: ChatIn, request: Request, con=Depends(get_con), u=Depends(current_user)):
    """同步回合（流式失败时的兜底）。"""
    msgs = [{"role": m.role, "content": m.content} for m in body.messages if (m.content or "").strip()]
    if not msgs:
        raise HTTPException(422, "empty messages")
    try:
        reply, results = _run_turn(request.app.state.settings, request.app.state.storage, u["id"], msgs)
    except Exception as e:
        raise HTTPException(502, "agent failed: " + str(e)[:200])
    return {"reply": reply, "results": results}


def _sse(event, data):
    return "event: %s\ndata: %s\n\n" % (event, json.dumps(data, ensure_ascii=False))


@router.post("/api/agent/stream")
async def stream(body: ChatIn, request: Request, u=Depends(current_user)):
    """SSE 流式回合：thinking → reply(含 results) → done。"""
    settings = request.app.state.settings
    storage = request.app.state.storage
    owner_id = u["id"]
    msgs = [{"role": m.role, "content": m.content} for m in body.messages if (m.content or "").strip()]
    if not msgs:
        raise HTTPException(422, "empty messages")

    async def gen():
        yield _sse("status", {"phase": "thinking"})
        try:
            reply, results = await asyncio.to_thread(_run_turn, settings, storage, owner_id, msgs)
        except Exception as e:
            yield _sse("reply", {"reply": "出错了：" + str(e)[:200], "results": []})
            yield _sse("done", {})
            return
        yield _sse("reply", {"reply": reply, "results": results})
        yield _sse("done", {})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
