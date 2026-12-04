"use client";
import { useEffect, useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Msg = { role: "user" | "assistant"; text: string };

const SUGGESTIONS = [
  "Where is my order?",
  "How do I get a refund?",
  "How do I cancel my plan?",
  "Is my data secure?",
];

const C = {
  bg: "#f4f6fb",
  ink: "#0f172a",
  muted: "#64748b",
  brand: "#2563eb",
  brandDark: "#1e40af",
  border: "#e2e8f0",
  agentBubble: "#ffffff",
  userBubble: "#2563eb",
};

export default function Page() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [email, setEmail] = useState("demo@example.com");
  const [sessionId] = useState(() => `web-${Date.now()}`);
  const [listening, setListening] = useState(false);
  const [showTraces, setShowTraces] = useState(false);
  const [traces, setTraces] = useState<any[]>([]);
  const [meta, setMeta] = useState("");
  const [escalated, setEscalated] = useState(false);
  const [citations, setCitations] = useState<any[]>([]);
  const [status, setStatus] = useState("");
  const [toolSteps, setToolSteps] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const recRef = useRef<any>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, status]);

  async function send(text: string) {
    if (!text.trim() || busy) return;
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setBusy(true);
    setStatus("Contacting agent — retrieving policies and running tools…");
    setToolSteps([]);
    setMeta("");
    setCitations([]);
    try {
      const res = await fetch(`${API}/api/chat`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, message: text, email: email || undefined }),
      });
      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let answer = "";
      setMessages((m) => [...m, { role: "assistant", text: "" }]);
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        for (const line of decoder.decode(value).split("\n")) {
          if (!line.startsWith("data: ")) continue;
          const evt = JSON.parse(line.slice(6));
          if (evt.type === "token") {
            if (!answer) setStatus("Streaming answer…");
            answer += evt.text;
            setMessages((m) => { const c = [...m]; c[c.length - 1] = { role: "assistant", text: answer }; return c; });
          } else if (evt.type === "done") {
            setStatus("");
            setToolSteps((evt.tools || []).map((t: any) => t.tool).filter(Boolean));
            setEscalated(!!evt.escalated);
            setCitations(evt.citations || []);
            setMeta(`confidence ${evt.confidence} · ${evt.latency_ms}ms · $${evt.cost_usd_est} est. · ${evt.escalated ? "escalated to human" : "answered"}`);
          }
        }
      }
    } catch (e) {
      setStatus("Could not reach the agent — the free demo backend may be waking up; please try again in a few seconds.");
    } finally {
      setBusy(false);
    }
  }

  function toggleVoice() {
    // Browser-side Web Speech API only — no telephony (per scaffold scope).
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) { alert("Speech recognition is not supported in this browser."); return; }
    if (listening) { recRef.current?.stop(); setListening(false); return; }
    const rec = new SR();
    rec.continuous = true; rec.interimResults = true;
    rec.onresult = (e: any) => {
      const transcript = Array.from(e.results).map((r: any) => r[0].transcript).join("");
      setInput(transcript);
      if (e.results[e.results.length - 1].isFinal) send(transcript);
    };
    rec.onend = () => setListening(false);
    recRef.current = rec; rec.start(); setListening(true);
  }

  async function loadTraces() {
    if (!showTraces) setTraces(await (await fetch(`${API}/api/traces`)).json());
    setShowTraces((s) => !s);
  }

  return (
    <main style={{ minHeight: "100vh", background: C.bg, color: C.ink, padding: "28px 16px 40px" }}>
      <style>{`
        @keyframes loopp-wave { 0%,100% { transform: scaleY(0.35); } 50% { transform: scaleY(1); } }
        @keyframes loopp-dot { 0%,60%,100% { transform: translateY(0); opacity: .4; } 30% { transform: translateY(-4px); opacity: 1; } }
      `}</style>
      <div style={{ maxWidth: 760, margin: "0 auto" }}>
        {/* Header */}
        <header style={{ background: `linear-gradient(135deg, ${C.brand} 0%, ${C.brandDark} 100%)`, borderRadius: 16, padding: "22px 24px", color: "#fff", boxShadow: "0 10px 30px rgba(37,99,235,.25)" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
            <div>
              <h1 style={{ margin: 0, fontSize: 24, letterSpacing: "-0.02em" }}>Loopp Support AI Agent</h1>
              <p style={{ margin: "6px 0 0", opacity: 0.9, fontSize: 14, lineHeight: 1.5 }}>
                RAG over support policies · LangGraph tool chain · confidence-gated escalation
              </p>
            </div>
            <span style={{ background: "rgba(255,255,255,.16)", border: "1px solid rgba(255,255,255,.35)", padding: "5px 10px", borderRadius: 999, fontSize: 12, whiteSpace: "nowrap" }}>
              ● Live demo · mock data
            </span>
          </div>
          <label style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 16, fontSize: 13, opacity: 0.95, flexWrap: "wrap" }}>
            Customer email (mock identity)
            <input value={email} onChange={(e) => setEmail(e.target.value)}
              style={{ width: 230, padding: "7px 10px", borderRadius: 8, border: "none", fontSize: 13, color: C.ink }} />
          </label>
        </header>

        {/* Chat card */}
        <section style={{ background: "#fff", border: `1px solid ${C.border}`, borderRadius: 16, marginTop: 16, boxShadow: "0 4px 20px rgba(15,23,42,.05)", overflow: "hidden" }}>
          <div ref={scrollRef} style={{ padding: "20px 18px", height: 380, overflowY: "auto", display: "flex", flexDirection: "column", gap: 12 }}>
            {messages.length === 0 && (
              <div style={{ margin: "auto", textAlign: "center", maxWidth: 460 }}>
                <div style={{ fontSize: 34 }}>💬</div>
                <p style={{ fontWeight: 600, margin: "8px 0 4px" }}>Ask the support agent anything</p>
                <p style={{ color: C.muted, fontSize: 13, margin: "0 0 14px", lineHeight: 1.55 }}>
                  Answers come only from the seeded support policies. Low-confidence or
                  out-of-scope questions escalate to a human — try one:
                </p>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "center" }}>
                  {SUGGESTIONS.map((s) => (
                    <button key={s} onClick={() => send(s)}
                      style={{ padding: "7px 12px", borderRadius: 999, border: `1px solid ${C.border}`, background: "#f8fafc", cursor: "pointer", fontSize: 13 }}>
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} style={{ display: "flex", justifyContent: m.role === "user" ? "flex-end" : "flex-start" }}>
                <div style={{
                  maxWidth: "82%", padding: "10px 14px", fontSize: 14.5, lineHeight: 1.55, whiteSpace: "pre-wrap",
                  borderRadius: m.role === "user" ? "16px 16px 4px 16px" : "16px 16px 16px 4px",
                  background: m.role === "user" ? C.userBubble : C.agentBubble,
                  color: m.role === "user" ? "#fff" : C.ink,
                  border: m.role === "user" ? "none" : `1px solid ${C.border}`,
                  boxShadow: "0 1px 3px rgba(15,23,42,.06)",
                }}>
                  {m.text || (
                    <span aria-label="Agent is typing">
                      {[0, 1, 2].map((d) => (
                        <span key={d} style={{ display: "inline-block", width: 6, height: 6, marginRight: 4, borderRadius: "50%", background: C.muted, animation: `loopp-dot 1.2s ease-in-out ${d * 0.18}s infinite` }} />
                      ))}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* Status + tool chain + meta */}
          {(status || toolSteps.length > 0 || meta) && (
            <div style={{ borderTop: `1px solid ${C.border}`, padding: "10px 16px", background: "#fbfcfe" }}>
              {status && <div style={{ color: C.brand, fontSize: 13 }}>{status}</div>}
              {toolSteps.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", marginTop: toolSteps.length && status ? 8 : 0 }}>
                  <span style={{ fontSize: 12, color: C.muted, marginRight: 2 }}>Tools executed:</span>
                  {toolSteps.map((t, i) => (
                    <span key={i} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <span style={{ background: "#eef2ff", color: C.brandDark, border: "1px solid #dbeafe", fontSize: 12, padding: "3px 8px", borderRadius: 999, fontFamily: "ui-monospace, monospace" }}>{t}</span>
                      {i < toolSteps.length - 1 && <span style={{ color: C.muted, fontSize: 12 }}>→</span>}
                    </span>
                  ))}
                </div>
              )}
              {meta && (
                <div style={{ marginTop: 8 }}>
                  <span style={{ fontSize: 12, color: escalated ? "#92400e" : "#166534", background: escalated ? "#fef3c7" : "#dcfce7", padding: "3px 9px", borderRadius: 999 }}>
                    {meta}
                  </span>
                </div>
              )}
              {citations.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <div style={{ fontSize: 12, color: C.muted, marginBottom: 5 }}>
                    {escalated ? "Policies checked before escalating:" : "Sources cited in this answer:"}
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                    {citations.map((c: any) => (
                      <div key={c.n} title={c.excerpt}
                        style={{ fontSize: 12.5, background: "#f8fafc", border: `1px solid ${C.border}`, borderRadius: 8, padding: "6px 10px", lineHeight: 1.45 }}>
                        <b>[{c.n}] {c.title}</b>
                        <span style={{ color: C.muted }}> · doc {c.doc_id} · chunk {c.chunk_id} · retrieval score {c.score}</span>
                        <div style={{ color: C.muted, fontSize: 12, marginTop: 2 }}>“{c.excerpt}…”</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Input row */}
          <div style={{ borderTop: `1px solid ${C.border}`, padding: 14, display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send(input)}
              placeholder="Ask about billing, refunds, cancellation…"
              style={{ flex: "1 1 260px", padding: "11px 14px", borderRadius: 10, border: `1px solid ${C.border}`, fontSize: 14, outlineColor: C.brand }} />
            <button onClick={() => send(input)} disabled={busy}
              style={{ padding: "11px 18px", borderRadius: 10, border: "none", background: busy ? "#93c5fd" : C.brand, color: "#fff", fontWeight: 600, cursor: busy ? "default" : "pointer", fontSize: 14 }}>
              {busy ? "Working..." : "Send"}
            </button>
            <button onClick={toggleVoice}
              style={{ padding: "11px 14px", borderRadius: 10, border: `1px solid ${listening ? "#fca5a5" : C.border}`, background: listening ? "#fef2f2" : "#fff", color: listening ? "#b91c1c" : C.ink, cursor: "pointer", fontSize: 14 }}>
              {listening ? "■ Stop voice" : "🎙 Voice"}
            </button>
            <button onClick={loadTraces}
              style={{ padding: "11px 14px", borderRadius: 10, border: `1px solid ${C.border}`, background: "#fff", cursor: "pointer", fontSize: 14 }}>
              {showTraces ? "Hide" : "Show"} observability
            </button>
          </div>
          {listening && (
            <div style={{ display: "flex", gap: 3, alignItems: "flex-end", height: 28, padding: "0 16px 14px" }} aria-label="Listening waveform">
              {[0, 1, 2, 3, 4, 5, 6].map((i) => (
                <span key={i} style={{ width: 5, height: 24, background: "#dc2626", borderRadius: 3, transformOrigin: "bottom", animation: `loopp-wave 0.9s ease-in-out ${i * 0.12}s infinite` }} />
              ))}
              <span style={{ marginLeft: 8, fontSize: 13, color: "#b91c1c" }}>Listening… speak now — tap Stop voice to interrupt</span>
            </div>
          )}
        </section>

        {/* Observability drawer */}
        {showTraces && (
          <section style={{ marginTop: 16, background: "#0b1220", color: "#dbeafe", borderRadius: 16, padding: "16px 18px" }}>
            <h2 style={{ margin: "0 0 4px", fontSize: 15 }}>Observability — request traces</h2>
            <p style={{ margin: "0 0 12px", fontSize: 12.5, color: "#93c5fd" }}>
              Prompt traces, tool calls, latency, token and cost estimates per turn (gpt-4o-mini rates).
            </p>
            {traces.length === 0 && <p style={{ fontSize: 13, color: "#93c5fd" }}>No traces yet — send a message first.</p>}
            <div style={{ display: "flex", flexDirection: "column", gap: 10, maxHeight: 340, overflowY: "auto" }}>
              {traces.map((t, i) => (
                <pre key={i} style={{ margin: 0, background: "#111c33", border: "1px solid #1e3a5f", borderRadius: 10, padding: 12, fontSize: 11.5, lineHeight: 1.5, overflowX: "auto" }}>
                  {JSON.stringify(t, null, 2)}
                </pre>
              ))}
            </div>
          </section>
        )}

        <p style={{ textAlign: "center", color: C.muted, fontSize: 12.5, marginTop: 18, lineHeight: 1.6 }}>
          All customer and policy data is fictional mock data. Voice uses the browser Web Speech API only.
          <br />Free-tier backend sleeps when idle — the first message may take up to a minute to wake it.
        </p>
      </div>
    </main>
  );
}
