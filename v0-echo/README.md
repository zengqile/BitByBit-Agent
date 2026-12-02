# v0-echo · 最小闭环

> 先让它学会说话。

v0 只有一个目标：把 **浏览器 → HTTP → 后端 → SSE → 浏览器** 这条线焊死。
除了这条线，什么都没有。

## 这一版有什么

```
POST /api/chat  { session_id, message }
        ↓  text/event-stream
data: {"type":"token","text":"你说了"}
data: {"type":"token","text":"：「你"}
...
data: {"type":"done","stats":{...}}
```

| 文件 | 干什么 |
|---|---|
| `backend/main.py` | 传输层：路由、SSE 编码、静态托管。四个版本里它几乎不变 |
| `backend/agent.py` | 机制层：这一版只有 `respond()` 一个生成器 |
| `frontend/src/useChat.js` | 把 SSE 流解析成事件，折叠成消息 |
| `frontend/src/App.jsx` | 把事件画出来 |

两个关键约定，后面三版都靠它们活着：

1. **一条 assistant 消息是一串事件，不是一段字符串。** 所以 v2 加 `tool_call`、v3 加 `step` 时，前端不用换数据结构。
2. **`session_id` 从 v0 就占好位。** 这一版收到就丢，v1 开始它变成"记忆的钥匙"，前端一行都不用改。

## 跑起来

```powershell
.\dev.ps1
```

或者手动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd backend
..\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

```powershell
# 前端（另开一个终端）
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173
```

想单端口跑（后端顺便托管打包产物）：

```powershell
cd frontend; npm run build
cd ..\backend; ..\.venv\Scripts\python.exe -m uvicorn main:app --port 8000
# 打开 http://127.0.0.1:8000
```

## 试一试

- 问 `你好呀` → 它复读一遍
- 连问两句 `我叫小林` / `我叫什么` → **它不知道**。这就是没有记忆的样子
- 问 `现在几点` → 它不会查，只会复读

## 这一版刻意留下的问题

- 服务端是**无记忆的纯函数**：同样的输入永远同样的输出
- 没有工具：时间、算术、字数，一概不会
- 没有循环：一问一答，答完就结束
- 流式是"假流式"：按 3 个字切片，只为了让链路可见

→ 下一版：[v1-memory](../v1-memory) 给对话装上状态
