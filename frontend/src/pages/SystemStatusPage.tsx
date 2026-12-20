import { useCallback, useEffect, useRef, useState } from "react";
import { Button, Card, Empty, ErrorBanner, Notice, Spinner, Title } from "../components/ui";
import { errMsg, getReport, getStatus, latestEvaluation, processPdf, runEvaluation, uploadPdf } from "../services/api";
import type { EvalRun, ExtractionReport, SystemStatus } from "../types/api";

function Stat({ label, value, tone }: { label: string; value: React.ReactNode; tone?: "ok" | "warn" }) {
  return <div className="border border-ink-600 rounded-lg bg-ink-900 p-3"><p className="text-[11px] uppercase tracking-wide text-zinc-500">{label}</p>
    <p className={`text-xl font-semibold mt-1 ${tone === "warn" ? "text-amber-300" : tone === "ok" ? "text-emerald-300" : "text-white"}`}>{value ?? "–"}</p></div>;
}

export default function SystemStatusPage() {
  const [s, setS] = useState<SystemStatus | null>(null);
  const [rep, setRep] = useState<ExtractionReport | null>(null);
  const [ev, setEv] = useState<(EvalRun & { ran_at?: string }) | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try { setS(await getStatus()); } catch (e) { setError(errMsg(e)); }
    getReport().then(setRep).catch(() => setRep(null));
    latestEvaluation().then(setEv).catch(() => setEv(null));
  }, []);
  useEffect(() => { refresh(); }, [refresh]);

  async function act(name: string, fn: () => Promise<unknown>, ok: string) {
    setBusy(name); setError(null); setMsg(null);
    try { await fn(); setMsg(ok); await refresh(); } catch (e) { setError(errMsg(e)); } finally { setBusy(null); }
  }

  if (!s && !error) return <Spinner label="Loading system status…" />;
  return (
    <div className="space-y-6">
      <Title sub="Processing state, indexes, models and the automated evaluation suite.">System Status</Title>
      <ErrorBanner message={error} onClose={() => setError(null)} />
      {msg && <Notice tone="ok">{msg}</Notice>}
      {!s && <Empty title="Backend not reachable">Start it with <code>uvicorn backend.main:app --reload</code> and check VITE_API_BASE_URL.</Empty>}
      {s && (
        <>
          <Card>
            <div className="flex flex-wrap items-center gap-3 mb-4">
              <h3 className="font-semibold text-white mr-auto">PDF processing</h3>
              <input ref={file} type="file" accept="application/pdf" hidden onChange={e => { const f = e.target.files?.[0]; if (f) act("upload", () => uploadPdf(f), `Uploaded ${f.name}. Now process it.`); e.target.value = ""; }} />
              <Button variant="ghost" disabled={!!busy} onClick={() => file.current?.click()}>Upload PDF</Button>
              <Button disabled={!!busy || s.pdf.files.length === 0} onClick={() => act("process", () => processPdf(false), "Processing finished.")}>{busy === "process" ? "Processing…" : "Process PDF"}</Button>
              <Button variant="ghost" disabled={!!busy || s.pdf.files.length === 0} onClick={() => act("force", () => processPdf(true), "Re-processing finished.")}>Force re-process</Button>
            </div>
            {busy && <Spinner label={busy === "upload" ? "Uploading…" : "Extracting text and tables, building indexes (about 30 s)…"} />}
            {s.pdf.files.length === 0 && <Notice tone="warn">No PDF in data/source/. Upload the brake manual or copy it there.</Notice>}
            <p className="text-xs text-zinc-500 mb-3">Files: {s.pdf.files.join(", ") || "none"} {s.pdf.processed_at && `· processed ${s.pdf.processed_at}`} {s.pdf.needs_processing && <span className="text-amber-300">· source changed or not yet processed</span>}</p>
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
              <Stat label="Total PDF pages" value={s.pdf.total_pages} /><Stat label="Indexed pages" value={s.pdf.indexed_pages} />
              <Stat label="Extracted chunks" value={s.counts.chunks} /><Stat label="Extracted tables" value={s.counts.tables} />
              <Stat label="Specifications" value={s.counts.specifications} /><Stat label="Maintenance rules" value={`${s.counts.maintenance_rules_established ?? 0} / ${(s.counts.maintenance_rules_established ?? 0) + (s.counts.maintenance_rule_gaps ?? 0)}`}
                tone={(s.counts.maintenance_rule_gaps ?? 0) > 0 ? "warn" : "ok"} />
            </div>
            {s.knowledge_gaps.map(g => <div key={g.code} className="mt-3"><Notice tone="warn"><b>{g.code.replace(/_/g, " ")}:</b> {g.text}</Notice></div>)}
          </Card>

          <div className="grid lg:grid-cols-2 gap-6">
            <Card>
              <h3 className="font-semibold text-white mb-3">Indexes &amp; models</h3>
              <div className="grid grid-cols-2 gap-3">
                <Stat label="FAISS index" value={s.faiss_index.exists ? `${s.faiss_index.vectors} vectors` : "missing"} tone={s.faiss_index.exists ? "ok" : "warn"} />
                <Stat label="SQLite FTS5" value={s.sqlite_index.fts5 ? `${s.sqlite_index.chunks_indexed} chunks` : "off"} tone="ok" />
              </div>
              <dl className="mt-4 text-sm space-y-1.5 text-zinc-300">
                <p>Vector engine: <b>{s.faiss_index.engine ?? "–"}</b> · dim {s.faiss_index.dimension ?? "–"}</p>
                <p>Embeddings requested: <b>{s.embeddings.requested_provider}</b> ({s.embeddings.requested_model})</p>
                <p>Embeddings in use: <b className={s.embeddings.effective_backend === "tfidf" ? "text-amber-300" : "text-emerald-300"}>{s.embeddings.effective_backend ?? "–"}</b></p>
                {s.embeddings.fallback_reason && <Notice tone="warn">Fallback active — {s.embeddings.fallback_reason}. Install sentence-transformers and re-process for neural embeddings.</Notice>}
                <p>Reranker: {s.reranker.enabled ? (s.reranker.active ? "active" : `unavailable (${s.reranker.error})`) : "disabled (optional)"}</p>
              </dl>
            </Card>
            <Card>
              <h3 className="font-semibold text-white mb-3">LLM configuration</h3>
              <dl className="text-sm space-y-1.5 text-zinc-300">
                <p>Provider: <b>{s.llm.provider}</b> {s.llm.model && `· ${s.llm.model}`}</p>
                <p>Reachable: <b className={s.llm.reachable ? "text-emerald-300" : "text-amber-300"}>{s.llm.reachable ? "yes" : "no"}</b> · model available: <b className={s.llm.model_available ? "text-emerald-300" : "text-amber-300"}>{s.llm.model_available ? "yes" : "no"}</b></p>
                {s.llm.message && <Notice tone={s.llm.reachable ? "ok" : "warn"}>{s.llm.message}</Notice>}
                <p className="text-xs text-zinc-500">Without an LLM the app still works: answers are deterministic extractions with the same citations. The LLM never decides maintenance statuses.</p>
              </dl>
            </Card>
          </div>

          <Card>
            <div className="flex items-center gap-3 mb-4"><h3 className="font-semibold text-white mr-auto">Automated evaluation</h3>
              <Button disabled={!!busy || !s.ready} onClick={() => act("eval", async () => setEv(await runEvaluation()), "Evaluation completed.")}>{busy === "eval" ? "Running…" : "Run evaluation suite"}</Button></div>
            {!ev && <Empty title="No evaluation run yet">Runs the question set (specifications, schedules, scenarios, troubleshooting, unavailable-answer cases) against the live system.</Empty>}
            {ev && (
              <>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
                  <Stat label="Passed" value={`${ev.summary.passed} / ${ev.summary.total}`} tone={ev.summary.failed === 0 ? "ok" : "warn"} />
                  <Stat label="Pass rate" value={`${Math.round(ev.summary.pass_rate * 100)}%`} /><Stat label="Correct citations" value={`${ev.summary.citation_correct} / ${ev.summary.total}`} />
                  <Stat label="Mode" value={<span className="text-sm">{ev.summary.llm_used}</span>} />
                </div>
                <div className="overflow-x-auto"><table className="w-full text-xs">
                  <thead className="text-left text-zinc-500 uppercase"><tr><th className="py-1.5">ID</th><th>Question</th><th>Expected</th><th>Actual</th><th>Pages</th><th>Cite</th><th>Result</th></tr></thead>
                  <tbody>{ev.results.map(r => (
                    <tr key={r.id} className="border-t border-ink-700 align-top">
                      <td className="py-1.5 font-mono">{r.id}</td><td className="pr-3">{r.question}</td><td className="pr-3 text-zinc-400">{r.expected_answer}</td>
                      <td className="pr-3 text-zinc-300 max-w-sm">{r.actual_answer.slice(0, 160)}</td><td className="font-mono text-zinc-500">{r.expected_pages?.join(", ")}</td>
                      <td>{r.citation_correct ? "✓" : "✗"}</td><td className={r.result === "PASS" ? "text-emerald-400" : "text-red-400"}>{r.result}</td></tr>))}</tbody></table></div>
              </>)}
          </Card>

          {rep && (
            <Card>
              <h3 className="font-semibold text-white mb-3">Extraction report</h3>
              {rep.warnings.length > 0 && <div className="space-y-2 mb-4">{rep.warnings.slice(0, 10).map((w, i) => <Notice key={i} tone="warn">{w}</Notice>)}</div>}
              <p className="text-xs uppercase tracking-wide text-zinc-500 mb-2">Pages requiring manual verification</p>
              <ul className="text-sm text-zinc-300 space-y-1">{rep.pages_requiring_manual_verification.map(v => <li key={v.pdf_page}><span className="font-mono text-zinc-400">PDF {v.pdf_page} / p.{v.printed_page}</span> — {v.reasons.join("; ")}</li>)}</ul>
              <p className="text-xs text-zinc-500 mt-4">Full report: data/extracted/extraction_report.md and GET /api/ingestion/report</p>
            </Card>)}
        </>
      )}
    </div>
  );
}
