"""
v1-memory —— 给对话装上状态

v0 里服务端是个"无记忆的纯函数"：同样的输入永远得到同样的输出。
这一版只加一个机制 —— 会话状态 —— 但把它拆成两层，因为真实 agent 的记忆也不止一层：

    短期记忆  messages  这轮对话说过的话，有顺序、会过期
    长期记忆  profile   从话里抽出来的事实，跨轮次保留

"记住"这个动作的实质只有一步：把记忆拼进上下文（build_context），
再让下一轮回答能看见它。这里没有真模型，所以用规则模拟；
但你换成 LLM 时，拼上下文的位置和写法是同一个。

另外注意：状态存在进程内存里 —— 重启就没了。这是故意的，见 README 末尾。
"""

from __future__ import annotations

import asyncio
import re

META = {
    "version": "v1-memory",
    "tagline": "同一扇门，门后现在站着一个人：它会记得你",
    "accent": "#5b9dff",
    "capabilities": ["streaming", "short-term memory", "profile memory"],
    "missing": ["tools", "loop"],
}

MAX_MESSAGES = 20        # 短期记忆只留最近 20 条
MAX_SESSIONS = 100       # 会话数量上限：防止内存无限涨（简易 LRU，够用就行）
CHUNK = 3
DELAY = 0.018

LABELS = {"name": "名字", "likes": "喜欢"}

# ---------------------------------------------------------------- 记忆的存放

STORE: dict[str, dict] = {}


def _session(session_id: str) -> dict:
    if session_id not in STORE and len(STORE) >= MAX_SESSIONS:
        STORE.pop(next(iter(STORE)))          # 最老的先走
    return STORE.setdefault(
        session_id,
        {"messages": [], "profile": {}, "turns": 0},
    )


def snapshot(session_id: str) -> dict:
    """给前端侧栏看的"当前状态"：存了什么，就照实给什么。"""
    s = _session(session_id)
    return {
        "messages": s["messages"][-MAX_MESSAGES:],
        "profile": dict(s["profile"]),
        "turns": s["turns"],
        "context": build_context(s),
    }


def reset(session_id: str) -> None:
    STORE.pop(session_id, None)


# ---------------------------------------------------------------- 抽取事实

PATTERNS = [
    ("name", re.compile(r"(?:我叫|叫我|我的名字(?:是|叫)?)\s*(?!什么|啥|谁|哪)([\u4e00-\u9fa5A-Za-z0-9_\-]{1,16})")),
    ("name", re.compile(r"\b(?:my name is|call me|i am|i'm)\s+([A-Za-z][A-Za-z0-9_\-]{0,20})", re.I)),
    ("likes", re.compile(r"我(?:很|最|特别)?(?:喜欢|爱|迷上)\s*([^，。,.！!？?；;\s]{1,16})")),
]

# "我叫什么" 里的"什么"不是名字 —— 规则系统的天真之处，得靠一个黑名单兜住
NOT_A_NAME = {"什么", "啥", "谁", "哪", "名字", "啥名字"}


def extract(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for key, pattern in PATTERNS:
        match = pattern.search(text)
        if match:
            value = match.group(1).strip()
            if key == "name" and value in NOT_A_NAME:
                continue
            found[key] = value
    return found


def describe(facts: dict) -> str:
    return "、".join(f"{LABELS.get(k, k)}是「{v}」" for k, v in facts.items())


# ---------------------------------------------------------------- 拼上下文

def build_context(s: dict) -> str:
    """把"记忆"变成一段可以塞给模型的文本 —— 这一步就是记忆的本质。"""
    lines = ["[system] 你是 BitByBit Agent v1，一个会记忆的对话助手。"]
    if s["profile"]:
        lines.append(f"[system] 关于用户的已知信息：{describe(s['profile'])}")
    for m in s["messages"][-6:]:
        lines.append(f"[{m['role']}] {m['content']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- 回答

ASK_NAME = re.compile(r"(我叫什么|我叫啥|我的名字|我是谁|记得我叫|知道我叫|我叫什么名字)")
ASK_RECALL = re.compile(r"(我刚才|我刚刚|上一句|上一轮|之前说|前面说|我说过什么|我说了啥)")
ASK_MEMORY = re.compile(r"(你记得|记得什么|记得啥|记不记得|你记了|记了什么)")


def compose(message: str, s: dict, prev_user: str | None, changed: dict) -> str:
    profile = s["profile"]
    name = profile.get("name")

    if ASK_NAME.search(message):
        if name:
            return f"你叫{name}。这不是猜的 —— 你说过之后，它就被写进服务端的画像里了。"
        return "我还不知道你叫什么。你说一句「我叫 XXX」，下一句我就记住了。"

    if ASK_RECALL.search(message):
        if prev_user:
            return f"你上一句说的是：「{prev_user}」。"
        return "这是我们这轮会话的第一句，还没有「上一句」可以翻。"

    if ASK_MEMORY.search(message):
        if not profile:
            return "画像还是空的 —— 你还没告诉我任何关于你自己的事。"
        return f"我记得：{describe(profile)}。这轮会话一共 {s['turns']} 句。"

    if changed:
        return f"记下了 —— {describe(changed)}。现在画像里有 {len(profile)} 条。"

    tail = []
    if name:
        tail.append(f"我记得你叫{name}")
    if s["turns"] > 1:
        tail.append(f"这已经是第 {s['turns']} 句了")
    suffix = f"（{'，'.join(tail)}）" if tail else "（我还没有任何关于你的信息）"
    return f"你说的是：「{message}」。{suffix}"


async def respond(message: str, session_id: str):
    s = _session(session_id)

    # 先取"上一句"，再把这句写进历史 —— 顺序错了就会读到自己
    prev_user = next(
        (m["content"] for m in reversed(s["messages"]) if m["role"] == "user"),
        None,
    )

    found = extract(message)
    changed = {k: v for k, v in found.items() if s["profile"].get(k) != v}
    s["profile"].update(changed)

    s["messages"].append({"role": "user", "content": message})
    s["turns"] += 1

    # 状态帧：让侧栏和界面同步看到"服务端到底记了什么"
    yield {"type": "state", "data": snapshot(session_id)}

    reply = compose(message, s, prev_user, changed)
    for start in range(0, len(reply), CHUNK):
        yield {"type": "token", "text": reply[start : start + CHUNK]}
        await asyncio.sleep(DELAY)

    s["messages"].append({"role": "assistant", "content": reply})
    s["messages"] = s["messages"][-MAX_MESSAGES:]

    yield {"type": "state", "data": snapshot(session_id)}
    yield {"type": "done", "stats": {"turns": s["turns"], "profile_size": len(s["profile"])}}
