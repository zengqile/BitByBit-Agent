import { useEffect, useRef, useState } from "react";
import { useChat, textOf } from "./useChat.js";

const ACCENT = "#7f8ea8";

const LADDER = [
  { id: "v0-echo", note: "最小闭环" },
  { id: "v1-memory", note: "+ 记忆" },
  { id: "v2-tools", note: "+ 工具" },
  { id: "v3-loop", note: "+ 循环" },
];

const EXAMPLES = ["你好呀", "我叫小林，记住我", "现在几点了？"];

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

function Card({ title, children }) {
  return (
    <section className="card">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

export default function App() {
  const [draft, setDraft] = useState("");
  const { messages, busy, send } = useChat();
  const streamRef = useRef(null);
  const taRef = useRef(null);

  useEffect(() => {
    const el = streamRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  // ?q=你好 可以直接带一个问题打开页面，方便演示和截图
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

  return (
    <div className="app" style={{ "--accent": ACCENT }}>
      <header className="topbar">
        <div className="brand">
          BitByBit<span>·</span>Agent
        </div>
        <span className="badge">v0-echo</span>
        <span className="tagline">最小闭环：只说回去，不记、不查、不循环</span>
      </header>

      <main className="stage">
        <section className="chat">
          <div className="stream" ref={streamRef}>
            {messages.length === 0 ? (
              <div className="empty">
                <h1>先让它学会说话</h1>
                <p>
                  v0 只有一个目标：把「你输入 → 后端处理 → 流式返回」这条线焊死。
                  <br />
                  它没有记忆、没有工具、不会循环。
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
          <Card title="这一版加了什么">
            <ul className="facts">
              <li>一条 <code>POST /api/chat</code> 的对话接口</li>
              <li>用 SSE 把回答逐片吐出来，前端边收边画</li>
              <li>事件协议：<code>token</code> / <code>done</code> / <code>error</code></li>
            </ul>
          </Card>

          <Card title="这一版故意没有">
            <ul className="facts missing">
              <li>记忆 —— 服务端不存任何东西</li>
              <li>工具 —— 不能查时间、不能算数</li>
              <li>循环 —— 一问一答，答完就结束</li>
            </ul>
            <p className="tip">试试连续问两句，第二句它完全不知道第一句说过什么。</p>
          </Card>

          <Card title="服务端状态">
            <pre className="state">{`{}  // 空：v0 没有任何状态`}</pre>
          </Card>

          <Card title="版本阶梯">
            <Ladder active="v0-echo" />
          </Card>
        </aside>
      </main>
    </div>
  );
}
