"""
HTTP 入口（四个版本完全相同）：把 agent 的逻辑包成 FastAPI 应用，
用 SSE 把过程一片一片推给前端。

传输层只认三件事，其余全交给 agent.py：

    POST /api/chat      一条消息 → 一串事件
    GET  /api/snapshot  侧栏要看的"当前状态"（给什么由 agent 决定）
    POST /api/reset     清空状态

agent 没实现某个钩子，就当作返回空 —— 所以 v0 根本不需要知道这三个接口存在。
这就是"接口只增不改"的落地方式：壳子不动，机制往里塞。
"""

from __future__ import annotations

import inspect
import json
import pathlib

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import agent

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "frontend" / "dist"

app = FastAPI(title=f"BitByBit-Agent · {agent.META['version']}", version="1.0.0")

# 开发时前端在 5173（Vite 有代理，其实走不到这里）；打包后同端口，也用不上。
# 留着只为让你用 curl / 别的页面直接打接口时不踩跨域的坑。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatIn(BaseModel):
    session_id: str = "default"
    message: str


class SessionIn(BaseModel):
    session_id: str = "default"


async def call_hook(name: str, *args, default=None):
    """调用 agent.py 里的可选钩子；没定义就返回默认值。"""
    fn = getattr(agent, name, None)
    if fn is None:
        return default
    out = fn(*args)
    if inspect.isawaitable(out):
        out = await out
    return out


def sse(event: dict) -> str:
    """一帧 SSE：data: {json}\\n\\n"""
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/api/health")
async def health():
    return {"ok": True, "version": agent.META["version"]}


@app.get("/api/meta")
async def meta():
    return agent.META


@app.get("/api/tools")
async def tools():
    return {"tools": getattr(agent, "TOOLS_PUBLIC", [])}


@app.get("/api/snapshot")
async def snapshot(session_id: str = "default"):
    return {"data": await call_hook("snapshot", session_id, default={})}


@app.post("/api/reset")
async def reset(body: SessionIn):
    await call_hook("reset", body.session_id)
    return {"ok": True}


@app.post("/api/chat")
async def chat(body: ChatIn):
    async def stream():
        try:
            async for event in agent.respond(body.message, body.session_id):
                yield sse(event)
        except Exception as exc:  # 别让一个异常把流掐死，否则前端一直转圈
            yield sse({"type": "error", "message": f"{type(exc).__name__}: {exc}"})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# `npm run build` 之后，同一个端口同时提供 API 和页面。
if DIST.exists():
    app.mount("/", StaticFiles(directory=str(DIST), html=True), name="static")
