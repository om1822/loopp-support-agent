"use client";
import { useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Msg = { role: "user" | "assistant"; text: string };

export default function Page() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [email, setEmail] = useState("demo@example.com");
  const [sessionId] = useState(() => `web-${Date.now()}`);
  const [listening, setListening] = useState(false);
  const [showTraces, setShowTraces] = useState(false);
  const [traces, setTraces] = useState<any[]>([]);
  const [meta, setMeta] = useState("");
  const [status, setStatus] = useState("");
  const [toolSteps, setToolSteps] = useState<string[]>([]);
  const recRef = useRef<any>(null);

  async function send(text: string) {
    if (!text.trim()) return;
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setStatus("Contacting agent — retrieving policies and running tools…");
    setToolSteps([]);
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
          setMeta(`confidence ${evt.confidence} · ${evt.latency_ms}ms · $${evt.cost_usd_est} est. · ${evt.escalated ? "escalated to human" : "answered"}`);
        }
      }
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
    setTraces(await (await fetch(`${API}/api/traces`)).json());
    setShowTraces((s) => !s);
  }

  return (
    <main style={{ maxWidth: 720, margin: "0 auto", padding: 24 }}>
      <h1>Loopp Support AI Agent</h1>
      <p style={{ color: "#555" }}>Mock demo — answers only from seeded support policies. Try "How do I get a refund?"</p>
      <label>Customer email (mock identity): <input value={email} onChange={(e) => setEmail(e.target.value)} style={{ width: 220 }} /></label>
      <div style={{ border: "1px solid #ddd", borderRadius: 8, padding: 16, minHeight: 300, marginTop: 12 }}>
        {messages.map((m, i) => (<p key={i}><b>{m.role === "user" ? "You" : "Agent"}:</b> {m.text}</p>))}
      </div>
      {status && <p style={{ color: "#2563eb", fontSize: 13 }}>{status}</p>}
      {toolSteps.length > 0 && (
        <p style={{ color: "#555", fontSize: 13 }}>
          Tools executed: {toolSteps.join(" → ")}
        </p>
      )}
      {meta && <p style={{ color: "#555", fontSize: 13 }}>{meta}</p>}
      <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send(input)} placeholder="Ask about billing, refunds, cancellation…" style={{ flex: 1, padding: 8 }} />
        <button onClick={() => send(input)}>Send</button>
        <button onClick={toggleVoice}>{listening ? "Stop voice" : "Voice"}</button>
        <button onClick={loadTraces}>{showTraces ? "Hide" : "Show"} observability</button>
      </div>
      {listening && (
        <div style={{ display: "flex", gap: 3, alignItems: "flex-end", height: 28, marginTop: 10 }} aria-label="Listening waveform">
          <style>{`@keyframes loopp-wave { 0%,100% { transform: scaleY(0.35); } 50% { transform: scaleY(1); } }`}</style>
          {[0, 1, 2, 3, 4, 5, 6].map((i) => (
            <span key={i} style={{ width: 5, height: 24, background: "#2563eb", borderRadius: 3, transformOrigin: "bottom", animation: `loopp-wave 0.9s ease-in-out ${i * 0.12}s infinite` }} />
          ))}
          <span style={{ marginLeft: 8, fontSize: 13, color: "#2563eb" }}>Listening… speak now, tap Stop voice to interrupt</span>
        </div>
      )}
      {showTraces && (<pre style={{ background: "#f6f6f6", padding: 12, overflow: "auto", fontSize: 12 }}>{JSON.stringify(traces, null, 2)}</pre>)}
    </main>
  );
}
