"""
v0-echo —— 最小可运行的对话闭环

这一版故意什么都没有，只证明一条链路是通的：

    浏览器 ──POST /api/chat──▶ FastAPI ──SSE──▶ 浏览器逐字渲染

它没有记忆、没有工具、没有循环。后面每一版只在这条链路上加一个机制，
并且接口只增不改 —— 所以 v1/v2/v3 能直接拿这一版的壳子往上长。
"""

from __future__ import annotations

import asyncio

META = {
    "version": "v0-echo",
    "tagline": "最小闭环：只说回去，不记、不查、不循环",
    "accent": "#7f8ea8",
    "capabilities": ["streaming"],
    "missing": ["memory", "tools", "loop"],
}

CHUNK_SIZE = 3      # 每次吐几个字：把"流式"变成肉眼可见的事
CHUNK_DELAY = 0.03  # 每个分片之间停一下


async def respond(message: str, session_id: str):
    """一条用户消息 = 一个异步生成器；每次 yield 就是一个 SSE 事件。

    session_id 在这一版里收到就丢掉 —— 但协议先占住这个字段，
    v1 开始它会变成"记忆的钥匙"，前端不用改。
    """
    reply = f"你说了：「{message}」。我是 v0-echo，只会把话原样送回来。"

    for start in range(0, len(reply), CHUNK_SIZE):
        yield {"type": "token", "text": reply[start : start + CHUNK_SIZE]}
        await asyncio.sleep(CHUNK_DELAY)

    yield {
        "type": "done",
        "stats": {"chars": len(reply), "chunks": -(-len(reply) // CHUNK_SIZE)},
    }
