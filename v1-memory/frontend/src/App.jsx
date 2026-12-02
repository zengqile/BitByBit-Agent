import { useEffect, useRef, useState } from "react";
import { useChat, textOf } from "./useChat.js";

const ACCENT = "#5b9dff";
const STORAGE_KEY = "bitbybit.session.v1";

const LADDER = [
  { id: "v0-echo", note: "最小闭环" },
  { id: "v1-memory", note: "+ 记忆" },
  { id: "v2-tools", note: "+ 工具" },
  { id: "v3-loop", note: "+ 循环" },
];

const EXAMPLES = ["我叫小林", "我喜欢冰美式", "我叫什么？", "你记得什么？"];

const EMPTY = { messages: [], profile: {}, turns: 0, context: "" };

function AssistantBubble({ msg }) {
  const text = textOf(msg);
  const err = msg.events.find((e) => e.type === "error");

  return (
    <div className="row assistant">
      <div className="avatar">AI</div>
      <div className="bubble">
        {text && <span className="text">{text}</span>}
        {msg.pending && <span className="caret" />}
        {!text && !msg.pending && !err && <span className="muted">（没有内容）</span>}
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
  const { messages, busy, sessionId, send, reset } = useChat({
    storageKey: STORAGE_KEY,
    resetUrl: "/api/reset",
    onState: setMem,
  });
  const streamRef = useRef(null);
  const taRef = useRef(null);

  // 页面一打开就把服务端的记忆拉回来 —— 聊天记录可以没有，记忆必须还在
  useEffect(() => {
    let alive = true;
    fetch(`/api/snapshot?session_id=${encodeURIComponent(sessionId)}`)
      .then((r) => r.json())
      .then(({ data }) => alive && data && setMem(data))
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
  const showStaleBanner = stored.length > 0 && messages.length === 0;

  return (
    <div className="app" style={{ "--accent": ACCENT }}>
      <header className="topbar">
        <div className="brand">
          BitByBit<span>·</span>Agent
        </div>
        <span className="badge">v1-memory</span>
        <span className="tagline">同一扇门，门后现在站着一个人：它会记得你</span>
      </header>

      <main className="stage">
        <section className="chat">
          <div className="stream" ref={streamRef}>
            {showStaleBanner && (
              <div className="banner">
                服务端还存着 {stored.length} 条消息、{profileEntries.length} 条画像。
                这页刷新过，聊天区是空的 —— 记忆在服务端，不在页面里。
              </div>
            )}

            {messages.length === 0 ? (
              <div className="empty">
                <h1>现在它会记得你</h1>
                <p>
                  先告诉它「我叫小林」，再说点别的，最后问它「我叫什么？」
                  <br />
                  右侧能看到记忆被拆成了两层：短期对话 + 长期画像。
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
              {busy ? "生成中" : "发送"}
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
            title={`短期记忆 · ${stored.length} 条`}
            action={
              stored.length > 0 ? (
                <button className="ghost" onClick={clear}>
                  清空
                </button>
              ) : null
            }
          >
            {stored.length ? (
              <ul className="mem-list">
                {stored.slice(-6).map((m, i) => (
                  <li key={i} className={m.role}>
                    <span className="role">{m.role === "user" ? "你" : "AI"}</span>
                    <span>{m.content}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="tip" style={{ margin: 0, border: 0, padding: 0 }}>
                还是空的。先说点什么，它就会出现在这里。
              </p>
            )}
          </Card>

          <Card title={`长期记忆 · 画像 ${profileEntries.length} 条`}>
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
                试试「我叫小林」「我喜欢冰美式」——
                这些事实会被抽出来单独存，不跟着对话一起过期。
              </p>
            )}
          </Card>

          <Card title="拼给模型的上下文">
            <pre className="state">{mem.context || "（空）"}</pre>
            <p className="tip">
              「记忆」不是玄学：就是把上面这段文本塞进 prompt。换真模型时，位置一模一样。
            </p>
          </Card>

          <Card title="版本阶梯">
            <Ladder active="v1-memory" />
          </Card>
        </aside>
      </main>
    </div>
  );
}
