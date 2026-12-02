"""
v2-tools —— 让它能"做事"

v0 只能说，v1 只能记，两个版本都改变不了世界。
这一版加的是**动作**：模型不再只能往外吐文字，还能吐一个"要执行的调用"。

一个工具由三部分组成：

    name          叫什么       —— 模型按名字选
    description   干什么       —— 模型按描述判断该不该选
    args          需要什么参数 —— 调用的形状

执行完把结果当成一次"观察"塞回上下文，再让模型说人话。
这里没有真 LLM，"选工具"用规则模拟；但
注册表 → 选择 → 调用 → 观察 → 回答 这条链路，和真 agent 一模一样。

注意这一版仍然带着 v1 的记忆 —— 每一版都是全量，只往上加，不推倒重来。
"""

from __future__ import annotations

import ast
import asyncio
import operator
import re
import time
from datetime import datetime

META = {
    "version": "v2-tools",
    "tagline": "它现在有了手：能查时间、能算数、能数数",
    "accent": "#f5a524",
    "capabilities": ["streaming", "memory", "tools"],
    "missing": ["loop"],
}

MAX_MESSAGES = 20
MAX_SESSIONS = 100
CHUNK = 3
DELAY = 0.015

LABELS = {"name": "名字", "likes": "喜欢"}

# ================================================================ 工具注册表

_TOOLS: dict[str, dict] = {}
TOOLS_PUBLIC: list[dict] = []


def tool(name: str, description: str, args: str):
    """注册一个工具。写完函数，它就在表里了 —— 加能力 = 加一个函数。"""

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
    """白名单求值：只允许数字、四则运算、括号。绝不用 eval()。"""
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


# ================================================================ 工具选择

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
    """规则版"工具选择"。真实 agent 这步是让模型输出一个 JSON。"""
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


# ================================================================ 记忆（v1 原样带过来）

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
    lines = ["[system] 你是 BitByBit Agent v2，一个会用工具、也会记事的助手。"]
    if s["profile"]:
        lines.append(f"[system] 关于用户的已知信息：{describe(s['profile'])}")
    if TOOLS_PUBLIC:
        lines.append("[system] 可用工具：" + "；".join(f"{t['name']} - {t['description']}" for t in TOOLS_PUBLIC))
    for m in s["messages"][-6:]:
        lines.append(f"[{m['role']}] {m['content']}")
    return "\n".join(lines)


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
        "这句话我没找到要调的工具 —— 我手上只有 now / calc / count 三件。"
    )


def answer_with_result(call: dict, output: str, ok: bool) -> str:
    name, args = call["name"], call["args"]
    if not ok:
        return f"工具没跑通：{output}"
    if name == "calc":
        return f"算出来了：{args.get('expr')} = {output}"
    if name == "now":
        return f"现在是 {output}。"
    if name == "count":
        return f"「{args.get('text', '')}」{output}。"
    return f"{name} 的结果：{output}"


async def respond(message: str, session_id: str):
    s = _session(session_id)

    prev_user = next((m["content"] for m in reversed(s["messages"]) if m["role"] == "user"), None)

    found = extract(message)
    changed = {k: v for k, v in found.items() if s["profile"].get(k) != v}
    s["profile"].update(changed)
    s["messages"].append({"role": "user", "content": message})
    s["turns"] += 1

    yield {"type": "state", "data": snapshot(session_id)}

    call = pick_tool(message)
    if call:
        yield {"type": "thinking", "text": f"这句要动手，不是空谈：调用 {call['name']}"}
        yield {"type": "tool_call", "id": "call_1", "name": call["name"], "args": call["args"]}

        started = time.perf_counter()
        await asyncio.sleep(0.18)  # 假装有点耗时，让你看得见"执行中"
        try:
            output, ok = run_tool(call["name"], call["args"]), True
        except Exception as exc:
            output, ok = f"{type(exc).__name__}: {exc}", False
        elapsed = int((time.perf_counter() - started) * 1000)

        yield {
            "type": "tool_result",
            "id": "call_1",
            "name": call["name"],
            "ok": ok,
            "output": output,
            "ms": elapsed,
        }
        reply = answer_with_result(call, output, ok)
    else:
        reply = chat_reply(message, s, prev_user, changed)

    for start in range(0, len(reply), CHUNK):
        yield {"type": "token", "text": reply[start : start + CHUNK]}
        await asyncio.sleep(DELAY)

    s["messages"].append({"role": "assistant", "content": reply})
    s["messages"] = s["messages"][-MAX_MESSAGES:]

    yield {"type": "state", "data": snapshot(session_id)}
    yield {"type": "done", "stats": {"turns": s["turns"], "tools": len(TOOLS_PUBLIC)}}
