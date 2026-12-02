import { useEffect, useRef, useState } from "react";
import { useChat } from "./useChat.js";

const ACCENT = "#34d399";
const STORAGE_KEY = "bitbybit.session.v3";

const LADDER = [
  { id: "v0-echo", note: "最小闭环" },
  { id: "v1-memory", note: "+ 记忆" },
  { id: "v2-tools", note: "+ 工具" },
  { id: "v3-loop", note: "+ 循环" },
];

const EXAMPLES = [
  "现在几点？顺便算一下 (18+24)*3，再看看「你好，世界」有几个字",
  "算一下 2**10",
  "今天几号？",
  "我叫小林，我喜欢冰美式",
];

const EMPTY = { messages: [], profile: {}, turns: 0, context: "", loop: null };

function ToolCard({ call, result }) {
  const argsText =
    Object.entries(call.args || {})
      .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
      .join(", ") || "—";

  return (
    <div className="tool-card">
      <div className="tool-head">
        <span className="tool-name">{call.name}</span>
        <span className="tool-args">{argsText}</span>
        {result ? (
          <span className={result.ok ? "ok" : "bad"}>{result.ms}ms</span>
        ) : (
          <span className="spinner" />
        )}
      </div>
      <div className="tool-body">
        <span className="arrow">→</span>
        {result ? (
          <span className={result.ok ? "tool-out" : "bad"}>{result.output}</span>
        ) : (
          <span className="muted">执行中…</span>
        )}
      </div>
    </div>
  );
}

const PHASE_LABEL = {
  think: "决定",
  observe: "观察",
  budget: "预算",
  verify: "自查",
};

const STATUS_LABEL = {
  idle: "待命",
  planning: "规划中",
  running: "执行中",
  done: "完成",
};

/** 把事件流按顺序画出来：文字 / 思考 / 步骤 / 工具卡，谁先来谁先上 */
function Blocks({ events, pending }) {
  const results = new Map();
  events.filter((e) => e.type === "tool_result").forEach((e) => results.set(e.id, e));

  const blocks = [];
  let buffer = "";
  const flush = () => {
    if (buffer) {
      blocks.push({ kind: "text", text: buffer });
      buffer = "";
    }
  };

  for (const ev of events) {
    if (ev.type === "token") buffer += ev.text;
    else if (ev.type === "thinking") {
      flush();
      blocks.push({ kind: "think", text: ev.text });
    } else if (ev.type === "step") {
      flush();
      blocks.push({ kind: "step", step: ev.data });
    } else if (ev.type === "tool_call") {
      flush();
      blocks.push({ kind: "tool", call: ev, result: results.get(ev.id) });
    }
  }
  flush();

  return (
    <>
      {blocks.map((b, i) => {
        const last = i === blocks.length - 1;
        if (b.kind === "text")
          return (
            <div className="text" key={i}>
              {b.text}
              {last && pending && <span className="caret" />}
            </div>
          );
        if (b.kind === "think")
          return (
            <div className="ponder" key={i}>
              {b.text}
            </div>
          );
        if (b.kind === "step")
          return (
            <div className={`step ${b.step.phase}`} key={i}>
              <span className="phase">{PHASE_LABEL[b.step.phase] || b.step.phase}</span>
              <span className="body">{b.step.text}</span>
            </div>
          );
        return <ToolCard key={i} call={b.call} result={b.result} />;
      })}
      {pending && blocks.length === 0 && <span className="caret" />}
    </>
  );
}

function AssistantBubble({ msg }) {
  const err = msg.events.find((e) => e.type === "error");
  return (
    <div className="row assistant">
      <div className="avatar">AI</div>
      <div className="bubble">
        <Blocks events={msg.events} pending={msg.pending} />
        {err && <div className="err">⚠ {err.message}</div>}
      </div>
    </div>
  );
}

function Ladder({ active }) {
  return (
    <ol className="ladder">
      {LADDER.map((v) => (
        <li key={v.id} className={v.id === active ? "on" : ""}>
          <span className="dot" />
          <span className="id">{v.id}</span>
          <span className="note">{v.note}</span>
        </li>
      ))}
    </ol>
  );
}

function Card({ title, action, children }) {
  return (
    <section className="card">
      <div className="card-head">
        <h3>{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

export default function App() {
  const [draft, setDraft] = useState("");
  const [mem, setMem] = useState(EMPTY);
  const [tools, setTools] = useState([]);
  const { messages, busy, sessionId, send, reset } = useChat({
    storageKey: STORAGE_KEY,
    resetUrl: "/api/reset",
    onState: setMem,
  });
  const streamRef = useRef(null);
  const taRef = useRef(null);

  useEffect(() => {
    let alive = true;
    fetch(`/api/snapshot?session_id=${encodeURIComponent(sessionId)}`)
      .then((r) => r.json())
      .then(({ data }) => alive && data && setMem(data))
      .catch(() => {});
    fetch("/api/tools")
      .then((r) => r.json())
      .then((d) => alive && setTools(d.tools || []))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [sessionId]);

  useEffect(() => {
    const el = streamRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  const bootRef = useRef(false);
  useEffect(() => {
    if (bootRef.current) return;
    bootRef.current = true;
    const q = new URLSearchParams(window.location.search).get("q");
    if (q) send(q);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submit = (e) => {
    e?.preventDefault();
    const text = draft;
    setDraft("");
    if (taRef.current) taRef.current.style.height = "auto";
    send(text);
  };

  const grow = (e) => {
    const el = e.target;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
    setDraft(el.value);
  };

  const clear = async () => {
    await reset();
    setMem(EMPTY);
  };

  const loop = mem.loop || { used: 0, budget: 4, planned: 0, status: "idle" };
  const pct = Math.min(100, Math.round((loop.used / Math.max(1, loop.budget)) * 100));
  const profileEntries = Object.entries(mem.profile || {});
  const stored = mem.messages || [];

  return (
    <div className="app" style={{ "--accent": ACCENT }}>
      <header className="topbar">
        <div className="brand">
          BitByBit<span>·</span>Agent
        </div>
        <span className="badge">v3-loop</span>
        <span className="tagline">它不再只做一件事：规划、行动、观察、再决定</span>
      </header>

      <main className="stage">
        <section className="chat">
          <div className="stream" ref={streamRef}>
            {messages.length === 0 ? (
              <div className="empty">
                <h1>它开始自己决定下一步</h1>
                <p>
                  {"一句话里塞三件事，它会先拆成待办，再一步一步做，做完自查。"}
                  <br />
                  注意看每次「决定 / 观察」之间的箭头 —— 那就是 agent 的循环体。
                </p>
              </div>
            ) : (
              messages.map((m) =>
                m.role === "user" ? (
                  <div className="row user" key={m.id}>
                    <div className="bubble">{m.text}</div>
                  </div>
                ) : (
                  <AssistantBubble key={m.id} msg={m} />
                )
              )
            )}
          </div>

          <form className="composer" onSubmit={submit}>
            <textarea
              ref={taRef}
              rows={1}
              value={draft}
              placeholder="说点什么…（Enter 发送，Shift+Enter 换行）"
              onChange={grow}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submit();
                }
              }}
            />
            <button className="send" type="submit" disabled={busy || !draft.trim()}>
              {busy ? "循环中" : "发送"}
            </button>
          </form>

          <div className="chips">
            {EXAMPLES.map((ex) => (
              <button key={ex} className="chip" onClick={() => send(ex)} disabled={busy}>
                {ex}
              </button>
            ))}
          </div>
        </section>

        <aside className="side">
          <Card
            title="循环"
            action={
              profileEntries.length || stored.length ? (
                <button className="ghost" onClick={clear}>
                  清空
                </button>
              ) : null
            }
          >
            <div className="budget">
              <span>
                {loop.used} / {loop.budget} 步
              </span>
              <span className="track">
                <span className="fill" style={{ width: `${pct}%` }} />
              </span>
            </div>
            <p className="tip">
              计划 {loop.planned} 件 · 状态 {STATUS_LABEL[loop.status] || loop.status}。
              <br />
              循环两个出口：待办清空，或者预算用完。
            </p>
          </Card>

          <Card title={`工具 · ${tools.length}`}>
            <ul className="facts">
              {tools.map((t) => (
                <li key={t.name}>
                  <code>{t.name}</code> {t.description}
                </li>
              ))}
            </ul>
          </Card>

          <Card title={`记忆 · 画像 ${profileEntries.length} 条`}>
            {profileEntries.length ? (
              <div className="kv">
                {profileEntries.map(([k, v]) => (
                  <span key={k}>
                    <em>{k}</em> {v}
                  </span>
                ))}
              </div>
            ) : (
              <p className="tip" style={{ margin: 0, border: 0, padding: 0 }}>
                说一句「我叫小林，我喜欢冰美式」—— 记忆和循环在这一版里同时活着。
              </p>
            )}
          </Card>

          <Card title="版本阶梯">
            <Ladder active="v3-loop" />
          </Card>
        </aside>
      </main>
    </div>
  );
}
