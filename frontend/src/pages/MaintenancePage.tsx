import { useState } from "react";
import { Link } from "react-router-dom";
import MissingInfo from "../components/MissingInfo";
import { Button, Card, CitationCard, Empty, ErrorBanner, Notice, Spinner, StatusBadge, STATUS_STYLE, Title } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useVehicle } from "../hooks/VehicleContext";
import { evaluate } from "../services/api";
import type { Recommendation, Status } from "../types/api";

const ORDER: Status[] = ["URGENT_PROFESSIONAL_INSPECTION", "DUE", "INSPECTION_REQUIRED", "UPCOMING", "INSUFFICIENT_INFORMATION", "NOT_DUE"];

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return <div><dt className="text-[11px] uppercase tracking-wide text-zinc-500">{label}</dt><dd className="text-sm text-zinc-200 mt-0.5">{children}</dd></div>;
}

function RecCard({ r }: { r: Recommendation }) {
  const [open, setOpen] = useState(false);
  const c0 = r.citations[0];
  return (
    <Card className={r.status === "URGENT_PROFESSIONAL_INSPECTION" ? "!border-red-800" : ""}>
      <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
        <div><h3 className="font-semibold text-white">{r.component}</h3>
          <p className="text-xs text-zinc-500">Priority {r.priority} · {r.basis === "manufacturer_requirement" ? "manufacturer requirement" : r.basis === "not_established_by_manual" ? "not established by the uploaded manual" : "application safety guidance"}</p></div>
        <StatusBadge status={r.status} />
      </div>
      <dl className="grid md:grid-cols-2 gap-x-6 gap-y-3">
        <Row label="Manufacturer requirement">{r.manufacturer_requirement}</Row>
        <Row label="Current measurement / condition">{r.current_measurement ?? <span className="text-zinc-500">not supplied</span>}</Row>
        <Row label="Vehicle information considered">{r.vehicle_information_considered.length ? r.vehicle_information_considered.join(" · ") : <span className="text-zinc-500">none</span>}</Row>
        <Row label="Previous service / replacement history">{r.history ?? <span className="text-zinc-500">none recorded</span>}</Row>
        <Row label="Reason">{r.reason}</Row>
        <Row label="Recommended action">{r.recommended_action}</Row>
      </dl>
      {r.safety_note && <div className="mt-3"><Notice tone="warn">{r.safety_note}</Notice></div>}
      {r.missing_information.length > 0 && <p className="mt-3 text-xs text-violet-300">Missing information: {r.missing_information.join("; ")}</p>}
      {r.assumptions.length > 0 && <div className="mt-2 text-xs text-amber-300 space-y-1">{r.assumptions.map((a, i) => <p key={i}>⚠ Assumption: {a}</p>)}</div>}
      <div className="mt-4 flex items-center gap-3 flex-wrap text-xs">
        {c0 ? <><span className="text-zinc-500">Source:</span><span className="font-mono text-am-light">printed p.{c0.printed_page}</span><span className="font-mono text-zinc-400">PDF p.{c0.pdf_page}</span><span className="text-zinc-400">section {c0.section}</span></>
          : <span className="text-zinc-500">No manual citation (no manual requirement applies)</span>}
        {r.citations.length > 0 && <button className="ml-auto text-zinc-400 hover:text-white underline" onClick={() => setOpen(o => !o)}>{open ? "Hide" : "Show"} source text ({r.citations.length})</button>}
      </div>
      {open && <div className="mt-3 space-y-2">{r.citations.map((c, i) => <CitationCard key={i} c={c} />)}</div>}
    </Card>
  );
}

export default function MaintenancePage() {
  const { ctx } = useVehicle();
  const { data, loading, error, setError, run } = useAsync(evaluate);
  const [narrative, setNarrative] = useState(false);
  return (
    <div className="space-y-6">
      <Title sub={<>Deterministic evaluation of <b className="text-zinc-300">{ctx?.vehicle_label}</b> against the requirements extracted from the manual. No LLM decides any status.</>}>Maintenance Recommendations</Title>
      <ErrorBanner message={error} onClose={() => setError(null)} />
      <div className="flex flex-wrap items-center gap-4">
        <Button onClick={() => run(narrative)} disabled={loading}>{loading ? "Evaluating…" : "Run maintenance assessment"}</Button>
        <label className="flex items-center gap-2 !normal-case !tracking-normal text-zinc-400 cursor-pointer"><input type="checkbox" className="!w-auto" checked={narrative} onChange={e => setNarrative(e.target.checked)} />Add LLM plain-language summary (optional)</label>
        <Link to="/vehicle" className="text-sm text-am-light underline ml-auto">Edit vehicle</Link>
      </div>
      {loading && <Spinner label="Evaluating rules and retrieving manual evidence…" />}
      {!data && !loading && <Empty title="No assessment yet">Run the assessment for your registered vehicle. Missing information is requested, never assumed.</Empty>}
      {data && data.personalised === false && data.needs_information && <MissingInfo needs={data.needs_information} onSaved={() => run(narrative)} title="A personalised recommendation needs some information about your vehicle first" />}
      {data && data.personalised !== false && (
        <>
          <Card>
            <h3 className="font-semibold text-white mb-3">Consolidated assessment · {data.evaluated_on}</h3>
            {data.recommendations.length === 0 ? <Notice tone="warn">{data.summary.headline}</Notice> : (
              <div className="flex flex-wrap gap-3">
                {ORDER.filter(s => data.summary.counts[s]).map(s => (
                  <div key={s} className={`border rounded-lg px-4 py-2 ${STATUS_STYLE[s].cls}`}><p className="text-2xl font-semibold leading-none">{data.summary.counts[s]}</p><p className="text-xs mt-1">{STATUS_STYLE[s].label}</p></div>
                ))}
              </div>
            )}
            <div className="mt-4 space-y-2">
              {data.applicability.notes.map((n, i) => <Notice key={i} tone={data.applicability.supported ? "info" : "warn"}>{n}</Notice>)}
              {data.context_notes.map((n, i) => <Notice key={i}>{n}</Notice>)}
              {data.narrative?.text && <Notice tone="ok"><b>Summary ({data.narrative.provider}):</b> {data.narrative.text}</Notice>}
              {data.narrative?.error && <Notice tone="warn">LLM summary unavailable: {data.narrative.error}</Notice>}
            </div>
            {data.missing_information.length > 0 && (
              <div className="mt-4"><p className="text-xs uppercase tracking-wide text-zinc-500 mb-1">Missing information that would improve this assessment</p>
                <ul className="text-sm text-violet-300 list-disc pl-5">{data.missing_information.map(m => <li key={m}>{m}</li>)}</ul></div>
            )}
          </Card>
          <div className="space-y-4">{data.recommendations.map(r => <RecCard key={r.rule_id} r={r} />)}</div>
          {data.follow_up_questions && data.follow_up_questions.length > 0 && (
            <details><summary className="cursor-pointer text-sm text-am-light">Improve this assessment: add what you know ({data.follow_up_questions.length} optional items)</summary>
              <div className="mt-3"><MissingInfo needs={data.follow_up_questions} onSaved={() => run(narrative)} /></div></details>)}
        </>
      )}
    </div>
  );
}
