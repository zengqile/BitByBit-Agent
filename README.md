# BitByBit-Agent

> 一次只加一个机制，把「agent」从四个字母拆成能跑的东西。

这不是教程，是一个**可运行的阶梯**：四个全量目录，每个都能独立启动，每个只比上一个大一点点。

```
v0-echo  ──▶  v1-memory  ──▶  v2-tools  ──▶  v3-loop
 会说话         会记事          会动手          会自己决定下一步
```

每一版回答同一个问题的不同部分：

| 版本 | 加的那一个机制 | 一句话 |
|---|---|---|
| [v0-echo](v0-echo) | 流式链路 | 浏览器 → HTTP → SSE → 浏览器，通了 |
| [v1-memory](v1-memory) | 会话状态 | 记忆 = 把过去拼进上下文 |
| [v2-tools](v2-tools) | 工具调用 | 动作 = 注册表 → 选择 → 调用 → 观察 |
| [v3-loop](v3-loop) | 循环控制 | 智能 = 规划 → 行动 → 观察 → 再决定 |

## 四个版本长什么样

| | |
|---|---|
| ![v0-echo](docs/screenshots/v0.png) | ![v1-memory](docs/screenshots/v1.png) |
| **v0**：一条链路，问什么复读什么 | **v1**：侧栏把记忆拆成"短期对话 / 长期画像 / 拼给模型的上下文" |
| ![v2-tools](docs/screenshots/v2.png) | ![v3-loop](docs/screenshots/v3.png) |
| **v2**：工具卡插在回答里，能看见"调了什么、返回什么、花了多久" | **v3**：每一步的「决定 / 观察」都在流里，一句话三件事走三步 |

## 为什么这么拆

因为 agent 的复杂度不是"功能多"，而是**机制叠机制**：

- 没有记忆，工具调用就只是一次性查询；
- 没有工具，记忆就只是复读机；
- 没有循环，多工具就永远只能用一个。

所以每一版都**只允许加一个机制**，然后把上一版"故意留下的问题"变成这一版的动机。
每个版本的 README 末尾都有一节「这一版刻意留下的问题」—— 那才是下一版的入口。

## 快速开始

每个版本都是独立项目，进目录、跑一个脚本：

```powershell
cd v0-echo
.\dev.ps1
```

| 版本 | 后端 | 前端 |
|---|---|---|
| v0-echo | http://127.0.0.1:8000 | http://127.0.0.1:5173 |
| v1-memory | http://127.0.0.1:8001 | http://127.0.0.1:5174 |
| v2-tools | http://127.0.0.1:8002 | http://127.0.0.1:5175 |
| v3-loop | http://127.0.0.1:8003 | http://127.0.0.1:5176 |

端口特意错开：四个版本可以同时开着，左边 v1 右边 v3，对比着问同一个问题。

依赖：Python 3.10+、Node 18+。`dev.ps1` 第一次跑会自动建 `.venv`、装 pip 和 npm 依赖。

## 怎么用这套东西学

**1. 先跑，再读代码。** 每个版本都先当黑盒用一遍，把 README 里的「试一试」走完。

**2. 用 diff 读，而不是从头读。** 版本之间是 git commit 分开的：

```powershell
git log --oneline
git diff v0-echo v1-memory -- backend/agent.py
```

一次只看一个机制，比读一个 800 行的 agent 代码有效得多。

**3. 每一版都问同一个问题：这个机制到底动了哪三行？**

- v1：`build_context()` 把 profile 拼进 prompt
- v2：`tool()` 装饰器往注册表里塞一个函数
- v3：`while pending:` 加一个 `if used >= MAX_STEPS: break`

**4. 故意把它弄坏。** 把 `MAX_STEPS` 改成 0、把 `build_context` 里的 profile 删掉、把工具表清空 —— 看它退化成哪一版。

## 目录

```
BitByBit-Agent/
├─ v0-echo/
│  ├─ backend/     main.py（传输层，四版几乎相同）+ agent.py（机制层）
│  ├─ frontend/    React + Vite，useChat.js 负责把 SSE 解析成事件
│  ├─ dev.ps1      一键启动
│  └─ README.md    这一版加了什么 / 刻意缺什么
├─ v1-memory/
├─ v2-tools/
└─ v3-loop/
```

后端依赖只有 `fastapi` + `uvicorn`；前端只有 `react` + `vite`。
**没有 LLM、没有 API key、没有数据库。** 机制用规则模拟，链路是真的。

## 三条设计约定

1. **每个版本是全量目录，不是补丁。** 复制目录来演进，随时能并排对比、随时能砍掉重来。
2. **接口只增不改。** `/api/chat` 的事件类型从 `token` 一路加到 `step`，前端老代码永远不炸。
3. **事件即数据。** 一条回答不是字符串，是一串事件（token / tool_call / step / state）。
   所以「过程」天生可展示 —— 这也是 agent 产品里"可观测性"的起点。

## 它不是什么

- 不是能上线的 agent：状态在内存里，重启就没
- 不接真模型：`pick_tool`、`plan` 是正则和分隔词
- 没有权限、没有重试、没有回退、没有并发

这些不是遗漏，是**留白**：每一个都够单独做一版。

## License

MIT
