import { useEffect, useRef, useState } from "react";
import { useChat } from "./useChat.js";

const ACCENT = "#f5a524";
const STORAGE_KEY = "bitbybit.session.v2";

const LADDER = [
  { id: "v0-echo", note: "最小闭环" },
  { id: "v1-memory", note: "+ 记忆" },
  { id: "v2-tools", note: "+ 工具" },
  { id: "v3-loop", note: "+ 循环" },
];

const EXAMPLES = ["算一下 (18+24)*3", "现在几点了？", "「你好，世界」有几个字？", "我叫小林"];

const EMPTY = { messages: [], profile: {}, turns: 0, context: "" };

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

/** 把事件流按顺序画出来：文字 / 思考 / 工具卡，谁先来谁先上 */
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

  const profileEntries = Object.entries(mem.profile || {});
  const stored = mem.messages || [];

  return (
    <div className="app" style={{ "--accent": ACCENT }}>
      <header className="topbar">
        <div className="brand">
          BitByBit<span>·</span>Agent
        </div>
        <span className="badge">v2-tools</span>
        <span className="tagline">它现在有了手：能查时间、能算数、能数数</span>
      </header>

      <main className="stage">
        <section className="chat">
          <div className="stream" ref={streamRef}>
            {messages.length === 0 ? (
              <div className="empty">
                <h1>它现在有了手</h1>
                <p>
                  从"只说"到"能做"只多了一步：模型可以输出一个工具调用，而不是一段文字。
                  <br />
                  看右侧「工具」—— 加一个能力，就是往注册表里加一个函数。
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
              {busy ? "执行中" : "发送"}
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
            title={`工具 · ${tools.length}`}
            action={
              stored.length > 0 ? (
                <button className="ghost" onClick={clear}>
                  清空记忆
                </button>
              ) : null
            }
          >
            <ul className="facts">
              {tools.map((t) => (
                <li key={t.name}>
                  <code>{t.name}</code> {t.description}
                </li>
              ))}
            </ul>
            <p className="tip">
              规则版"选择"：先认算术，再认时间，再认字数。换成真模型，这里就是一个 tool_choice。
            </p>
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
                说一句「我叫小林」试试 —— 工具负责做事，记忆负责认识你，两套机制在这一版里同时活着。
              </p>
            )}
          </Card>

          <Card title={`对话 · ${stored.length} 条`}>
            {stored.length ? (
              <ul className="mem-list">
                {stored.slice(-5).map((m, i) => (
                  <li key={i} className={m.role}>
                    <span className="role">{m.role === "user" ? "你" : "AI"}</span>
                    <span>{m.content}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="tip" style={{ margin: 0, border: 0, padding: 0 }}>
                还是空的。
              </p>
            )}
          </Card>

          <Card title="版本阶梯">
            <Ladder active="v2-tools" />
          </Card>
        </aside>
      </main>
    </div>
  );
}
