import { useState } from "react";
import MissingInfo from "../components/MissingInfo";
import { Button, Card, CitationCard, Empty, ErrorBanner, Notice, PageBadge, Spinner, StatusBadge, Title } from "../components/ui";
import { useVehicle } from "../hooks/VehicleContext";
import { useAsync } from "../hooks/useAsync";
import { troubleshoot } from "../services/api";
import type { Citation, TroubleResponse } from "../types/api";

const EXAMPLES = ["Squeaking noise from the rear brakes", "Grinding noise during braking", "Unusual brake pedal feel", "Brake warning light is on", "Vehicle pulling to one side during braking", "Brake vibration when slowing down"];

function Cite({ cits, i }: { cits: Citation[]; i: number }) {
  const c = cits[i];
  return c ? <span className="ml-2 align-middle"><PageBadge c={c} /></span> : null;
}

export default function TroubleshootingPage() {
  const { ctx } = useVehicle();
  const [text, setText] = useState("");
  const { data, loading, error, setError, run } = useAsync(troubleshoot);
  const d: TroubleResponse | null = data;
  return (
    <div className="space-y-6">
      <Title sub={<>For <b className="text-zinc-300">{ctx?.vehicle_label}</b>. A possible cause is shown only when the manual states one; related limits are references, not diagnoses.</>}>Brake Troubleshooting</Title>
      <ErrorBanner message={error} onClose={() => setError(null)} />
      <Card>
        <textarea rows={3} placeholder="Describe the symptom, e.g. squeaking noise from the rear brakes" value={text} onChange={e => setText(e.target.value)} />
        <div className="flex flex-wrap items-center gap-2 mt-3">
          <Button disabled={loading || text.trim().length < 3} onClick={() => run(text)}>{loading ? "Searching manual…" : "Find manual-supported information"}</Button>
          {EXAMPLES.map(e => <button key={e} onClick={() => { setText(e); run(e); }} className="text-xs px-3 py-1.5 rounded-full border border-ink-500 hover:border-am text-zinc-400">{e}</button>)}
        </div>
      </Card>
      {loading && <Spinner label="Retrieving manual evidence…" />}
      {!d && !loading && <Empty title="No symptom entered yet">The assistant will not invent diagnoses: if the manual is silent it says so.</Empty>}
      {d && (
        <div className="space-y-5">
          {d.safety_warnings.map((w, i) => <Notice key={i} tone="warn">⚠ {w}</Notice>)}
          {d.symptom_categories.length > 0 && <p className="text-sm text-zinc-400">Recognised as: {d.symptom_categories.map(c => c.label).join(" · ")}</p>}

          <Card>
            <h3 className="font-semibold text-white mb-3">Manual-supported possible causes</h3>
            {d.possible_causes.length === 0 ? <p className="text-sm text-zinc-400">The manual states no cause for this symptom.</p> : (
              <ul className="space-y-3">{d.possible_causes.map((c, i) => (
                <li key={i} className="text-sm border-l-2 border-am pl-3">
                  <p className="text-zinc-100">“{c.statement}”<Cite cits={d.citations} i={c.citation} /></p>
                  {c.cause && <p className="text-xs text-zinc-400 mt-1">Stated condition: <span className="text-zinc-300">{c.cause}</span>{c.effect && <> → <span className="text-zinc-300">{c.effect}</span></>}</p>}
                  <p className="text-[11px] text-zinc-500 mt-0.5">{c.symptom}{c.has_explicit_cause ? "" : " · statement relates to this symptom but states no explicit cause"}</p>
                </li>))}</ul>)}
          </Card>

          <Card>
            <h3 className="font-semibold text-white mb-3">Inspection guidance from the manual</h3>
            {d.inspection_guidance.length === 0 ? <p className="text-sm text-zinc-400">No manual inspection steps matched this symptom.</p> :
              <ul className="space-y-2 text-sm">{d.inspection_guidance.map((g, i) => <li key={i}>{g.text}<Cite cits={d.citations} i={g.citation} /></li>)}</ul>}
            {d.related_references.length > 0 && (
              <div className="mt-4"><p className="text-xs uppercase tracking-wide text-zinc-500 mb-2">Related manual statements and limits (references only – the manual does not state these as causes)</p>
                <ul className="space-y-1.5 text-sm text-zinc-300">{d.related_references.map((g, i) => <li key={i}>{g.text}<Cite cits={d.citations} i={g.citation} /></li>)}</ul></div>)}
          </Card>

          {d.vehicle_checks && d.vehicle_checks.length > 0 && (
            <Card className="!border-am-dark"><h3 className="font-semibold text-white mb-1">Your vehicle's recorded data vs. the manual's limits</h3>
              <p className="text-xs text-zinc-500 mb-3">Computed by the rule engine from your registered vehicle — not a diagnosis of the symptom.</p>
              <ul className="space-y-2 text-sm">{d.vehicle_checks.map(c => (
                <li key={c.rule_id} className="flex flex-wrap items-start gap-2"><StatusBadge status={c.status} /><span><b>{c.component}</b> — {c.reason}
                  {c.citations[0] && <span className="ml-2"><PageBadge c={c.citations[0]} /></span>}</span></li>))}</ul></Card>)}
          {d.needs_information && d.needs_information.length > 0 && (
            <details><summary className="cursor-pointer text-sm text-am-light">Add measurements to check your vehicle against the manual's limits</summary>
              <div className="mt-3"><MissingInfo needs={d.needs_information} onSaved={() => run(text)} /></div></details>)}

          {d.not_established_by_manual.length > 0 && (
            <Card><h3 className="font-semibold text-white mb-3">What the manual does not establish</h3>
              <ul className="space-y-2 text-sm text-amber-200">{d.not_established_by_manual.map((g, i) => <li key={i}>• {g.text}</li>)}</ul></Card>)}

          <details><summary className="cursor-pointer text-sm text-zinc-400 hover:text-white">Supporting citations ({d.citations.length})</summary>
            <div className="mt-3 grid md:grid-cols-2 gap-3">{d.citations.map((c, i) => <CitationCard key={i} c={c} />)}</div></details>
          <p className="text-xs text-zinc-500">{d.disclaimer}</p>
        </div>
      )}
    </div>
  );
}
