"""
v3-loop —— 让它自己决定"下一步做什么"

v2 解决了"能动手"，但一句话只有一个动作：它调完一次就收工。
真实任务往往要好几步，而且**下一步做什么，取决于上一步看到了什么**。

这一版加的是**控制流**，也就是 agent 这个词里真正像"智能体"的部分：

    规划 plan  →  行动 act  →  观察 observe  →  决定要不要继续
      ↑                                              │
      └──────────────────────────────────────────────┘

三个必须回答的问题，都写在代码里：

  1. 循环什么时候**继续**？  —— 还有待办任务
  2. 循环什么时候**停**？    —— 待办空了，或者步数预算用完
  3. 结果怎么**收敛**成一段话？—— 把每次观察拼起来，统一收尾

第 2 条是最容易被忽略、也最容易出事的一条：没有预算的循环不是 agent，是死循环。
"""

from __future__ import annotations

import ast
import asyncio
import operator
import re
import time
from datetime import datetime

META = {
    "version": "v3-loop",
    "tagline": "它不再只做一件事：规划、行动、观察、再决定",
    "accent": "#34d399",
    "capabilities": ["streaming", "memory", "tools", "loop"],
    "missing": [],
}

MAX_STEPS = 4          # 步数预算：循环必须有上限
MAX_MESSAGES = 20
MAX_SESSIONS = 100
CHUNK = 3
DELAY = 0.012

LABELS = {"name": "名字", "likes": "喜欢"}

# ================================================================ 工具注册表（v2 原样）

_TOOLS: dict[str, dict] = {}
TOOLS_PUBLIC: list[dict] = []


def tool(name: str, description: str, args: str):
    def decorate(fn):
        _TOOLS[name] = {"fn": fn, "spec": {"name": name, "description": description, "args": args}}
        TOOLS_PUBLIC.append(_TOOLS[name]["spec"])
        return fn

    return decorate


_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}


def _safe_eval(node: ast.AST):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp):
        op = _OPS.get(type(node.op))
        if op is None:
            raise ValueError("不支持的运算符")
        left, right = _safe_eval(node.left), _safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e6):
            raise ValueError("幂太大，拒绝计算")
        return op(left, right)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _safe_eval(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    raise ValueError("表达式里只能有数字和 + - * / // % ** ( )")


@tool("now", "查询当前日期和时间", '{"_": "无参数"}')
def tool_now(args: dict) -> str:
    now = datetime.now()
    week = "一二三四五六日"[now.weekday()]
    return now.strftime("%Y-%m-%d %H:%M:%S") + f"（周{week}）"


@tool("calc", "计算算术表达式，支持 + - * / // % ** 和括号", '{"expr": "string"}')
def tool_calc(args: dict) -> str:
    expr = str(args.get("expr", "")).strip()
    if not expr:
        raise ValueError("expr 不能为空")
    if len(expr) > 120:
        raise ValueError("表达式太长")
    value = _safe_eval(ast.parse(expr, mode="eval"))
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 10)
    return str(value)


@tool("count", "统计一段文本的字符数与中文字数", '{"text": "string"}')
def tool_count(args: dict) -> str:
    text = str(args.get("text", ""))
    if not text:
        raise ValueError("text 不能为空")
    chars = len(text)
    no_space = len(re.sub(r"\s", "", text))
    cjk = len(re.findall(r"[\u4e00-\u9fa5]", text))
    return f"共 {chars} 字符（不含空白 {no_space}），其中中文 {cjk} 个"


def run_tool(name: str, args: dict) -> str:
    spec = _TOOLS.get(name)
    if spec is None:
        raise KeyError(f"没有这个工具：{name}")
    return spec["fn"](args)


# ================================================================ 工具选择（v2 原样）

CALC_HINT = re.compile(r"(算|计算|等于|结果)")
TIME_HINT = re.compile(r"(几点|什么时间|现在时间|日期|几号|星期几|周几)")
COUNT_HINT = re.compile(r"(多少字|几个字|字数|字符数|多长)")
EXPR_RE = re.compile(r"[0-9(（][0-9\s\+\-\*/×÷%\.()（）]*")
QUOTED = re.compile(r"[「“\"']([^」”\"']+)[」”\"']")


def normalize_expr(raw: str) -> str:
    s = raw.strip()
    for a, b in (("×", "*"), ("÷", "/"), ("（", "("), ("）", ")"), ("＝", "=")):
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s).rstrip("+-*/%")


def pick_tool(message: str) -> dict | None:
    has_expr = bool(re.search(r"\d\s*[\+\-\*/×÷]\s*[0-9(（]", message))
    if has_expr or (CALC_HINT.search(message) and re.search(r"\d", message)):
        match = EXPR_RE.search(message)
        if match:
            return {"name": "calc", "args": {"expr": normalize_expr(match.group(0))}}

    if TIME_HINT.search(message):
        return {"name": "now", "args": {}}

    if COUNT_HINT.search(message):
        quoted = QUOTED.search(message)
        return {"name": "count", "args": {"text": quoted.group(1) if quoted else message}}

    return None


# ================================================================ 记忆（v1 原样）

STORE: dict[str, dict] = {}


def _session(session_id: str) -> dict:
    if session_id not in STORE and len(STORE) >= MAX_SESSIONS:
        STORE.pop(next(iter(STORE)))
    return STORE.setdefault(session_id, {"messages": [], "profile": {}, "turns": 0})


def snapshot(session_id: str) -> dict:
    s = _session(session_id)
    return {
        "messages": s["messages"][-MAX_MESSAGES:],
        "profile": dict(s["profile"]),
        "turns": s["turns"],
        "context": build_context(s),
        "tools": [t["name"] for t in TOOLS_PUBLIC],
    }


def reset(session_id: str) -> None:
    STORE.pop(session_id, None)


PATTERNS = [
    ("name", re.compile(r"(?:我叫|叫我|我的名字(?:是|叫)?)\s*(?!什么|啥|谁|哪)([\u4e00-\u9fa5A-Za-z0-9_\-]{1,16})")),
    ("name", re.compile(r"\b(?:my name is|call me|i am|i'm)\s+([A-Za-z][A-Za-z0-9_\-]{0,20})", re.I)),
    ("likes", re.compile(r"我(?:很|最|特别)?(?:喜欢|爱|迷上)\s*([^，。,.！!？?；;\s]{1,16})")),
]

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


def build_context(s: dict) -> str:
    lines = ["[system] 你是 BitByBit Agent v3，会规划、会用工具、会记事。"]
    if s["profile"]:
        lines.append(f"[system] 关于用户的已知信息：{describe(s['profile'])}")
    lines.append("[system] 可用工具：" + "；".join(f"{t['name']} - {t['description']}" for t in TOOLS_PUBLIC))
    for m in s["messages"][-6:]:
        lines.append(f"[{m['role']}] {m['content']}")
    return "\n".join(lines)


# ================================================================ 规划

# 一句话里出现这些词，就当它是"两件事"
SPLIT = re.compile(r"[。；;！!？?\n]+|(?:，\s*)?(?:顺便|另外|然后|还有|同时|接着|再看看|再看)")


def split_tasks(message: str) -> list[str]:
    parts = [p.strip(" ，,、") for p in SPLIT.split(message)]
    return [p for p in parts if p]


def plan(message: str) -> list[dict]:
    """把一句话拆成待办。真实 agent 这一步是让模型输出 plan（一个 JSON 数组）。"""
    tasks = []
    for part in split_tasks(message):
        tasks.append({"label": part, "call": pick_tool(part), "text": part})
    return tasks or [{"label": message, "call": pick_tool(message), "text": message}]


def shorten(text: str, limit: int = 26) -> str:
    text = text.replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + "…"


# ================================================================ 回答

ASK_NAME = re.compile(r"(我叫什么|我叫啥|我的名字|我是谁|记得我叫|知道我叫)")
ASK_RECALL = re.compile(r"(我刚才|我刚刚|上一句|上一轮|之前说|前面说|我说过什么|我说了啥)")
ASK_MEMORY = re.compile(r"(你记得|记得什么|记得啥|记不记得|你记了|记了什么)")


def chat_reply(message: str, s: dict, prev_user: str | None, changed: dict) -> str:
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

    return (
        f"你说的是：「{message}」。\n"
        "这句我没有可执行的步骤 —— 手上只有 now / calc / count 三件工具。"
    )


def answer_with_result(call: dict, output: str, ok: bool) -> str:
    name, args = call["name"], call["args"]
    if not ok:
        return f"工具没跑通：{output}"
    if name == "calc":
        return f"{args.get('expr')} = {output}"
    if name == "now":
        return f"现在是 {output}"
    if name == "count":
        return f"「{args.get('text', '')}」{output}。"
    return f"{name} 的结果：{output}"


# ================================================================ 主循环

async def respond(message: str, session_id: str):
    s = _session(session_id)

    prev_user = next((m["content"] for m in reversed(s["messages"]) if m["role"] == "user"), None)
    found = extract(message)
    changed = {k: v for k, v in found.items() if s["profile"].get(k) != v}
    s["profile"].update(changed)
    s["messages"].append({"role": "user", "content": message})
    s["turns"] += 1

    tasks = plan(message)
    tool_tasks = [t for t in tasks if t["call"] is not None]
    chat_tasks = [t for t in tasks if t["call"] is None]

    def state(used: int, status: str) -> dict:
        data = snapshot(session_id)
        data["loop"] = {
            "used": used,
            "budget": MAX_STEPS,
            "planned": len(tool_tasks),
            "status": status,
        }
        return data

    yield {"type": "state", "data": state(0, "planning")}

    # 没有要动手的事 —— 不跑循环，直接回答（这也是真 agent 的常见分支）
    if not tool_tasks:
        reply = chat_reply(message, s, prev_user, changed)
        for start in range(0, len(reply), CHUNK):
            yield {"type": "token", "text": reply[start : start + CHUNK]}
            await asyncio.sleep(DELAY)
        s["messages"].append({"role": "assistant", "content": reply})
        s["messages"] = s["messages"][-MAX_MESSAGES:]
        yield {"type": "state", "data": state(0, "done")}
        yield {"type": "done", "stats": {"steps": 0, "tasks": 0}}
        return

    if len(tool_tasks) > 1:
        yield {
            "type": "thinking",
            "text": f"这句话里其实有 {len(tool_tasks)} 件事，先拆开，再一件一件做。",
        }

    pending = list(tool_tasks)
    observations: list[dict] = []
    used = 0

    while pending:
        # ---- 停止条件 1：预算 ----
        if used >= MAX_STEPS:
            yield {
                "type": "step",
                "data": {
                    "index": used,
                    "phase": "budget",
                    "text": f"步数预算 {MAX_STEPS} 用完，还有 {len(pending)} 件事没做 —— 循环必须能停在这里",
                },
            }
            break

        used += 1
        task = pending.pop(0)
        call = task["call"]

        # ---- 决定：这一步做什么 ----
        yield {
            "type": "step",
            "data": {
                "index": used,
                "phase": "think",
                "text": f"还差 {len(pending) + 1} 件事，先处理「{shorten(task['label'])}」",
            },
        }

        # ---- 行动 ----
        yield {"type": "tool_call", "id": f"call_{used}", "name": call["name"], "args": call["args"]}
        started = time.perf_counter()
        await asyncio.sleep(0.12)
        try:
            output, ok = run_tool(call["name"], call["args"]), True
        except Exception as exc:
            output, ok = f"{type(exc).__name__}: {exc}", False
        elapsed = int((time.perf_counter() - started) * 1000)
        yield {
            "type": "tool_result",
            "id": f"call_{used}",
            "name": call["name"],
            "ok": ok,
            "output": output,
            "ms": elapsed,
        }

        observations.append({"label": task["label"], "call": call, "output": output, "ok": ok})

        # ---- 观察，然后决定继续还是收尾 ----
        tail = "没有待办了，收尾" if not pending else f"还剩 {len(pending)} 件，继续"
        yield {
            "type": "step",
            "data": {
                "index": used,
                "phase": "observe",
                "text": f"{call['name']} 返回「{shorten(output)}」→ {tail}",
            },
        }
        yield {"type": "state", "data": state(used, "running")}

    # ---- 收尾前的自查：计划了几件，做完了几件 ----
    unfinished = len(tool_tasks) - len(observations)
    yield {
        "type": "step",
        "data": {
            "index": used,
            "phase": "verify",
            "text": f"计划 {len(tool_tasks)} 件，完成 {len(observations)} 件"
            + (f"，有 {unfinished} 件被预算拦下" if unfinished else ""),
        },
    }

    if len(observations) == 1 and len(tool_tasks) == 1:
        reply = answer_with_result(observations[0]["call"], observations[0]["output"], observations[0]["ok"])
    else:
        if unfinished:
            head = f"我做到第 {len(observations)} 步就停了（预算 {MAX_STEPS} 步）："
        else:
            head = f"我分 {len(observations)} 步做完了（预算 {MAX_STEPS} 步）："
        lines = [head]
        for i, obs in enumerate(observations, start=1):
            lines.append(f"{i}. {shorten(obs['label'], 30)}\n   → {answer_with_result(obs['call'], obs['output'], obs['ok'])}")
        if unfinished:
            lines.append(f"· 还有 {unfinished} 件事没做：步数预算用完了。")
        reply = "\n".join(lines)

    if chat_tasks:
        reply += "\n\n" + chat_reply(chat_tasks[0]["text"], s, prev_user, changed)

    for start in range(0, len(reply), CHUNK):
        yield {"type": "token", "text": reply[start : start + CHUNK]}
        await asyncio.sleep(DELAY)

    s["messages"].append({"role": "assistant", "content": reply})
    s["messages"] = s["messages"][-MAX_MESSAGES:]

    yield {"type": "state", "data": state(used, "done")}
    yield {"type": "done", "stats": {"steps": used, "tasks": len(tool_tasks)}}
