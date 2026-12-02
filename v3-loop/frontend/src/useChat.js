import { useCallback, useEffect, useRef, useState } from "react";

const uid = () => Math.random().toString(36).slice(2, 10);

/**
 * 一条 assistant 消息 = 一串"事件"，而不是一段字符串。
 *
 * 这是整套设计里最重要的一个决定：前端只负责"把事件画出来"。
 * v0 只认 token，v1 多认 state，v2 多认 tool_call，v3 多认 step ——
 * 数据结构不变，渲染层各自长各自的肉。
 */
export function useChat({ onState, resetUrl, storageKey } = {}) {
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [sessionId, setSessionId] = useState(() => {
    if (storageKey) {
      try {
        const saved = localStorage.getItem(storageKey);
        if (saved) return saved; // 刷新页面还能接上同一个会话 —— 记忆在服务端，钥匙在浏览器
      } catch {
        /* 无痕模式之类，忽略 */
      }
    }
    return `s-${uid()}`;
  });
  const busyRef = useRef(false);

  useEffect(() => {
    if (!storageKey) return;
    try {
      localStorage.setItem(storageKey, sessionId);
    } catch {
      /* 同上 */
    }
  }, [storageKey, sessionId]);

  const patchMessage = useCallback((id, updater) => {
    setMessages((prev) => prev.map((m) => (m.id === id ? updater(m) : m)));
  }, []);

  const send = useCallback(
    async (raw) => {
      const text = String(raw ?? "").trim();
      if (!text || busyRef.current) return;

      busyRef.current = true;
      setBusy(true);

      const userMsg = { id: uid(), role: "user", text };
      const reply = { id: uid(), role: "assistant", events: [], pending: true };
      setMessages((prev) => [...prev, userMsg, reply]);

      const push = (ev) =>
        patchMessage(reply.id, (m) => ({ ...m, events: [...m.events, ev] }));

      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId, message: text }),
        });
        if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          let cut;
          while ((cut = buffer.indexOf("\n\n")) !== -1) {
            const block = buffer.slice(0, cut);
            buffer = buffer.slice(cut + 2);

            const line = block.split("\n").find((l) => l.startsWith("data:"));
            if (!line) continue;

            let ev;
            try {
              ev = JSON.parse(line.slice(5).trim());
            } catch {
              continue;
            }

            // 侧栏用的状态帧：不属于某条消息，交给外面
            if (ev.type === "state") {
              onState?.(ev.data);
              continue;
            }
            push(ev);
          }
        }
      } catch (err) {
        push({ type: "error", message: String(err?.message || err) });
      } finally {
        patchMessage(reply.id, (m) => ({ ...m, pending: false }));
        busyRef.current = false;
        setBusy(false);
      }
    },
    [onState, patchMessage, sessionId]
  );

  const reset = useCallback(async () => {
    if (resetUrl) {
      try {
        await fetch(resetUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId }),
        });
      } catch {
        /* 重置失败也不该挡住界面 */
      }
    }
    setMessages([]);
    setSessionId(`s-${uid()}`);
  }, [resetUrl, sessionId]);

  return { messages, busy, sessionId, send, reset };
}

/** 把一个 assistant 消息里的 token 拼回文字 */
export const textOf = (msg) =>
  msg.events
    .filter((e) => e.type === "token")
    .map((e) => e.text)
    .join("");
