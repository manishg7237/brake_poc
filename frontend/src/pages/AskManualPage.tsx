import { useRef, useState } from "react";
import MissingInfo from "../components/MissingInfo";
import { Button, Card, CitationCard, ErrorBanner, Notice, Spinner, StatusBadge, Title } from "../components/ui";
import { useVehicle } from "../hooks/VehicleContext";
import { askManual, errMsg } from "../services/api";
import type { AskResponse } from "../types/api";

interface Turn { role: "user" | "assistant"; content: string; res?: AskResponse }
const EXAMPLES = ["When should my brake fluid be replaced?", "What brake maintenance is due for my vehicle?", "What is the minimum front brake disc thickness?",
  "What is the minimum brake pad lining thickness?", "What are the handbrake maintenance requirements?", "What could cause rear brake squealing?"];
const SUBSYSTEMS = ["", "Front Disc Brake", "Rear Disc Brakes", "Hand Brake", "Brake Actuation System", "Power Brake System", "Anti-lock Braking System (ABS)"];

function renderAnswer(text: string, onRef: (id: string) => void) {
  return text.split(/(\[E\d+\])/g).map((part, i) => /^\[E\d+\]$/.test(part)
    ? <button key={i} className="text-am-light font-semibold hover:underline mx-0.5" onClick={() => onRef(part.slice(1, -1))}>{part}</button>
    : <span key={i}>{part}</span>);
}

export default function AskManualPage() {
  const { ctx } = useVehicle();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [q, setQ] = useState("");
  const [sub, setSub] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  async function send(text: string) {
    if (text.trim().length < 3 || busy) return;
    const history = turns.map(t => ({ role: t.role, content: t.content }));
    setTurns(t => [...t, { role: "user", content: text }]); setQ(""); setBusy(true); setError(null);
    try {
      const res = await askManual(text, history, sub);
      setTurns(t => { const n = [...t, { role: "assistant" as const, content: res.answer, res }]; setSelected(n.length - 1); return n; });
    } catch (e) { setError(errMsg(e)); } finally { setBusy(false); setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), 50); }
  }
  const sel = selected !== null ? turns[selected]?.res : undefined;

  return (
    <div className="grid lg:grid-cols-[1.1fr_1fr] gap-6">
      <div className="space-y-4">
        <Title sub={<>Every question automatically uses your registered vehicle — <b className="text-zinc-300">{ctx?.vehicle_label}</b>. Answers are built only from retrieved manual passages; evidence is on the right.</>}>Ask the Brake Manual</Title>
        <ErrorBanner message={error} onClose={() => setError(null)} />
        {turns.length === 0 && (
          <Card>
            <p className="text-sm text-zinc-400 mb-3">Try a question:</p>
            <div className="flex flex-wrap gap-2">{EXAMPLES.map(e => <button key={e} onClick={() => send(e)} className="text-xs px-3 py-1.5 rounded-full border border-ink-500 hover:border-am text-zinc-300">{e}</button>)}</div>
          </Card>
        )}
        <div className="space-y-3">
          {turns.map((t, i) => t.role === "user" ? (
            <div key={i} className="ml-auto max-w-[85%] bg-am-dark/30 border border-am-dark rounded-xl px-4 py-2.5 text-sm text-white">{t.content}</div>
          ) : (
            <div key={i} onClick={() => setSelected(i)} className={`cursor-pointer rounded-xl border p-4 text-sm ${selected === i ? "border-am bg-ink-800" : "border-ink-600 bg-ink-900"}`}>
              {t.res && !t.res.sufficient_evidence && <p className="text-xs font-semibold text-amber-300 mb-2">⚠ The manual does not fully establish this</p>}
              <div className="whitespace-pre-wrap leading-relaxed text-zinc-200">{renderAnswer(t.content, id => { setSelected(i); setFocus(id); })}</div>
              {t.res?.vehicle_answer && (
                <div className="mt-3 border border-am-dark bg-am-dark/10 rounded-lg p-3">
                  <p className="text-[11px] uppercase tracking-wide text-am-light mb-1">Applied to your vehicle</p>
                  <p className="whitespace-pre-wrap text-zinc-100">{t.res.vehicle_answer}</p>
                  {t.res.vehicle_assessment && t.res.vehicle_assessment.length > 0 && <div className="mt-2 flex flex-wrap gap-2">{t.res.vehicle_assessment.map(a => <StatusBadge key={a.rule_id} status={a.status} />)}</div>}
                </div>)}
              {t.res?.safety_note && <p className="mt-3 text-xs text-amber-300">{t.res.safety_note}</p>}
              {i === turns.length - 1 && t.res?.needs_information && t.res.needs_information.length > 0 && (
                <div className="mt-3" onClick={e => e.stopPropagation()}>
                  <MissingInfo needs={t.res.needs_information} compact onSaved={() => send(t.res!.question)}
                    title={t.res.needs_information.some(n => n.blocking) ? "To answer this for your vehicle I need:" : "Add this to check your vehicle against the manual:"} />
                </div>)}
              <p className="mt-3 text-[11px] text-zinc-500">{t.res?.answer_mode === "llm" ? `Written by ${t.res.llm.provider} (${t.res.llm.model}) from the evidence` : t.res?.answer_mode === "troubleshooting" ? "Answered by the evidence-based troubleshooting engine (causes only where the manual states them)" : t.res?.answer_mode === "rule_engine" ? "Personalised answer from the deterministic rule engine (no LLM decides any status)" : "Deterministic extractive answer (no LLM used)"}
                {t.res?.llm.fallback_reason ? ` · ${t.res.llm.fallback_reason}` : ""}</p>
            </div>
          ))}
          {busy && <Spinner label="Retrieving evidence…" />}
          <div ref={endRef} />
        </div>
        <form onSubmit={e => { e.preventDefault(); send(q); }} className="flex flex-col gap-2 sticky bottom-0 bg-ink-950 pt-2">
          <div className="flex gap-2">
            <input placeholder="Ask about brake specifications, maintenance or procedures…" value={q} onChange={e => setQ(e.target.value)} />
            <Button type="submit" disabled={busy || q.trim().length < 3}>Ask</Button>
          </div>
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <span>Limit to:</span>
            <select className="!w-auto !py-1" value={sub} onChange={e => setSub(e.target.value)}>{SUBSYSTEMS.map(s => <option key={s} value={s}>{s || "All brake sections"}</option>)}</select>
            {turns.length > 0 && <button type="button" className="ml-auto hover:text-white" onClick={() => { setTurns([]); setSelected(null); }}>Clear conversation</button>}
          </div>
        </form>
      </div>

      <div className="space-y-4">
        <Title sub="Exact passages the answer relies on, with printed and PDF page numbers.">Supporting evidence</Title>
        {!sel && <Card><p className="text-sm text-zinc-500">Ask a question to see the retrieved manual evidence.</p></Card>}
        {sel && (
          <>
            {sel.knowledge_gaps.map(g => <Notice key={g.code} tone="warn"><b>{g.code.replace(/_/g, " ")}</b> — {g.text}</Notice>)}
            {sel.citations.length === 0 && <Notice>No evidence passages were retrieved.</Notice>}
            {sel.citations.map(c => (
              <div key={c.citation_id} className={focus === c.citation_id ? "ring-1 ring-am rounded-lg" : ""}><CitationCard c={c} /></div>
            ))}
            <details className="text-xs text-zinc-500">
              <summary className="cursor-pointer hover:text-zinc-300">Retrieval details (hybrid search)</summary>
              <p className="mt-2">Query used: <span className="text-zinc-300">{sel.retrieval.query_used}</span> · key-term coverage {Math.round(sel.retrieval.coverage * 100)}%</p>
              <p>Engine: {JSON.stringify(sel.retrieval.engine)}</p>
              <table className="mt-2 w-full"><thead><tr className="text-left"><th>#</th><th>chunk</th><th>vector rank</th><th>keyword rank</th><th>fused score</th><th>boosts</th></tr></thead>
                <tbody>{sel.retrieval.hits.map(h => <tr key={h.chunk_id}><td>{h.rank}</td><td className="font-mono">{h.chunk_id}</td><td>{h.vector_rank ?? "–"}</td><td>{h.keyword_rank ?? "–"}</td><td>{h.score}</td><td>{h.boosts.join(", ")}</td></tr>)}</tbody></table>
            </details>
          </>
        )}
      </div>
    </div>
  );
}
