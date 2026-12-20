import { useState } from "react";
import { Button, Card, Empty, ErrorBanner, Notice, PageBadge, Spinner, Title } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { getTables, searchSources } from "../services/api";
import type { TableRec } from "../types/api";

const SUBS = ["", "Front Disc Brake", "Rear Disc Brakes", "Hand Brake", "Brake Actuation System", "Power Brake System", "Anti-lock Braking System (ABS)"];
const TYPES = ["", "specification", "table", "procedure", "procedure_note", "warning", "description", "troubleshooting", "repair_code", "schedule"];

function TableView({ t }: { t: TableRec }) {
  const rows = t.rows as Record<string, unknown>[];
  return (
    <div className="border border-ink-600 rounded-lg overflow-hidden mb-4">
      <div className="px-3 py-2 bg-ink-900 flex flex-wrap gap-2 items-center text-xs">
        <span className="font-mono text-am-light">{t.table_id}</span><span className="text-zinc-300">{t.table_type.replace(/_/g, " ")}</span>
        <span className="text-zinc-500">{t.subsystem}</span><PageBadge c={{ printed_page: t.printed_page, pdf_page: t.pdf_page, text: "" }} />
        <span className={`ml-auto ${t.reliability === "ok" ? "text-emerald-400" : "text-amber-400"}`}>{t.reliability === "ok" ? "verified against page text" : "requires manual verification"}</span>
      </div>
      <table className="w-full text-sm">
        <thead className="text-left text-[11px] uppercase text-zinc-500"><tr>
          {t.table_type === "specification" && <><th className="px-3 py-1.5">Group</th><th>Parameter</th><th>Values</th><th>Units</th></>}
          {t.table_type === "repair_operation_time" && <><th className="px-3 py-1.5">Item</th><th>Side</th><th>Code</th></>}
          {t.table_type === "maintenance_schedule" && <><th className="px-3 py-1.5">Item</th><th>Marks per service column / interval</th></>}
        </tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-ink-700 align-top">
              {t.table_type === "specification" && <>
                <td className="px-3 py-1.5 text-zinc-500">{String(r.group ?? "")}</td><td>{String(r.label || "(label not printed)")}</td>
                <td className="font-mono text-zinc-200">{(r.cells as string[]).join("  |  ")}</td><td className="text-zinc-500">{((r.units as (string | null)[]) ?? []).filter(Boolean).join(", ")}</td></>}
              {t.table_type === "repair_operation_time" && <><td className="px-3 py-1.5">{String(r.label)}</td><td>{String(r.side ?? "")}</td><td className="font-mono text-am-light">{String(r.code)}</td></>}
              {t.table_type === "maintenance_schedule" && <><td className="px-3 py-1.5">{String(r.description)}</td><td className="font-mono">{r.marks ? (r.marks as boolean[]).map((m, k) => `${t.service_columns?.[k]?.km ?? "?"} km:${m ? "x" : "-"}`).join("  ") : String(r.interval)}</td></>}
            </tr>))}
        </tbody>
      </table>
      {t.warnings.length > 0 && <div className="px-3 py-2 text-xs text-amber-300 border-t border-ink-700">{t.warnings.map((w, i) => <p key={i}>⚠ {w}</p>)}</div>}
    </div>
  );
}

export default function SourceExplorerPage() {
  const [q, setQ] = useState(""); const [sub, setSub] = useState(""); const [ct, setCt] = useState(""); const [pg, setPg] = useState("");
  const search = useAsync(searchSources); const tables = useAsync(getTables);
  return (
    <div className="space-y-6">
      <Title sub="Inspect exactly what was extracted from the PDF: retrieved passages, extracted tables, page numbers, sections and content types.">Source Explorer</Title>
      <ErrorBanner message={search.error || tables.error} />
      <Card>
        <form className="grid md:grid-cols-[1fr_200px_170px_auto] gap-3 items-end" onSubmit={e => { e.preventDefault(); if (q.trim().length > 1) search.run(q, sub, ct); }}>
          <div><label>Search the manual (hybrid)</label><input value={q} onChange={e => setQ(e.target.value)} placeholder="e.g. handbrake clicks, brake disc thickness" /></div>
          <div><label>Sub-system filter</label><select value={sub} onChange={e => setSub(e.target.value)}>{SUBS.map(s => <option key={s} value={s}>{s || "All"}</option>)}</select></div>
          <div><label>Content type</label><select value={ct} onChange={e => setCt(e.target.value)}>{TYPES.map(s => <option key={s} value={s}>{s || "All"}</option>)}</select></div>
          <Button type="submit" disabled={search.loading || q.trim().length < 2}>Search</Button>
        </form>
      </Card>
      {search.loading && <Spinner />}
      {search.data && (
        <div className="space-y-3">
          <p className="text-xs text-zinc-500">{search.data.results.length} passages · vector engine {search.data.engine.vector_engine} · embeddings {search.data.engine.embedding_backend}</p>
          {search.data.results.map(r => (
            <div key={r.chunk.chunk_id} className="border border-ink-600 rounded-lg bg-ink-800 p-4">
              <div className="flex flex-wrap items-center gap-2 text-xs mb-2">
                <span className="font-semibold text-white">#{r.rank}</span><span className="font-mono text-zinc-500">{r.chunk.chunk_id}</span>
                <PageBadge c={{ printed_page: r.chunk.printed_page, pdf_page: r.chunk.pdf_page, text: "" }} />
                <span className="text-zinc-400">section {r.chunk.section}</span><span className="px-1.5 py-0.5 rounded bg-ink-700 text-zinc-300">{r.chunk.content_type}</span>
                <span className="text-zinc-500">{r.chunk.subsystem}</span>
                <span className="ml-auto text-zinc-600">fused {r.score} · vector #{r.vector_rank ?? "–"} · keyword #{r.keyword_rank ?? "–"}</span>
              </div>
              <p className="text-sm text-zinc-300 whitespace-pre-wrap leading-relaxed">{r.chunk.text}</p>
              {r.chunk.flags && r.chunk.flags.length > 0 && <p className="text-xs text-amber-400 mt-2">⚠ {r.chunk.flags.join(", ")}</p>}
            </div>))}
        </div>
      )}
      <Card>
        <h3 className="font-semibold text-white mb-3">Extracted tables</h3>
        <div className="flex gap-3 items-end mb-4">
          <div className="w-48"><label>PDF page (blank = all)</label><input type="number" min={1} value={pg} onChange={e => setPg(e.target.value)} /></div>
          <Button variant="ghost" onClick={() => tables.run(pg ? Number(pg) : undefined)} disabled={tables.loading}>Load tables</Button>
        </div>
        {tables.loading && <Spinner />}
        {!tables.data && !tables.loading && <Empty title="Tables not loaded">Tables keep headers, rows, values and units together. Tables that could not be verified are flagged.</Empty>}
        {tables.data && tables.data.length === 0 && <Notice>No tables on that page.</Notice>}
        {tables.data?.map(t => <TableView key={t.table_id} t={t} />)}
      </Card>
    </div>
  );
}
