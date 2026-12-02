# v1-memory · 记忆

> 同一扇门，门后现在站着一个人：它会记得你。

v0 的 `/api/chat` 是个无记忆的纯函数。这一版只加**一个机制**：会话状态。

## 这一版加了什么

| 层 | 存在哪 | 是什么 | 会过期吗 |
|---|---|---|---|
| 短期记忆 | `messages[]` | 这轮对话说过的话，有顺序 | 会，只留最近 20 条 |
| 长期记忆 | `profile{}` | 从话里抽出来的事实（名字 / 喜好） | 不会，一直留着 |

关键动作只有一个：**把记忆拼进上下文**（`build_context()`），让下一轮回答看得见它。
换成真 LLM 时，这段拼接就是你的 prompt，位置一模一样。

## 协议上多了什么

```
state   { messages, profile, turns, context }   侧栏用它画"服务端到底记了什么"
```

前端还多了两个通用接口的用法：

```
GET  /api/snapshot?session_id=...   页面刷新后把记忆拉回来
POST /api/reset                     清空这个会话
```

会话钥匙 `session_id` 存在浏览器 `localStorage` 里，记忆存在服务端 ——
所以**刷新页面聊天区会空，但记忆还在**。这条边界值得亲手试一次。

## 跑起来

```powershell
.\dev.ps1
```

或者手动：

```powershell
# 后端
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd backend
..\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8001
```

```powershell
# 前端（另开一个终端）
cd frontend
npm install
npm run dev        # http://127.0.0.1:5174
```

## 试一试

1. `我叫小林` → 右侧「长期记忆」立刻多一条 `name 小林`
2. `我喜欢冰美式` → 画像变成两条
3. `我叫什么？` → 它答得出来
4. 刷新页面 → 聊天区空了，但右侧记忆还在，再问「你记得什么？」
5. 点「清空」→ 它又变成一张白纸

## 这一版刻意留下的问题

- 状态在进程内存里：**后端一重启，记忆全没了**。真实系统要换 Redis / 数据库，还要考虑过期与隔离。
- 抽取靠正则：`我叫` 后面跟什么都当名字，遇到「我叫了辆车」就会记错。这是规则的天真之处，也是后面接模型的动机。
- 上下文只塞最近 6 条：对话一长，早期信息就靠 `profile` 兜底 —— 这已经是"摘要/检索"要解决的问题了。
- 它仍然**不能做事**：问时间、问算术，它只会复读。→ 见 [v2-tools](../v2-tools)
