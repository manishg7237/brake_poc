import type { VehicleContext } from "../types/api";
import { Card, Notice } from "./ui";

/** Step 2 result: what the backend established after the vehicle was saved. */
export default function ContextSummary({ ctx }: { ctx: VehicleContext }) {
  const a = ctx.applicability;
  const specs = (ctx.applicable_specifications ?? []).filter(s => s.used_by_rules);
  return (
    <div className="space-y-4">
      <Card>
        <h3 className="font-semibold text-white mb-3">1 · Manual coverage validation</h3>
        {a && <div className="space-y-2">
          <Notice tone={a.supported ? "ok" : "warn"}>{a.supported ? "✓ This vehicle is covered by the uploaded workshop manual." : "✗ This vehicle is NOT covered by the uploaded workshop manual."}</Notice>
          {a.notes.map((n, i) => <p key={i} className="text-sm text-zinc-300">• {n}</p>)}
          {a.supported && <p className="text-xs text-amber-300">Variant and model year can't be verified from the manual's text; they are recorded as entered.</p>}
        </div>}
        {ctx.manual && <p className="text-xs text-zinc-500 mt-3">Manual: {ctx.manual.source_documents.join(", ")} · {ctx.manual.pages} pages · {Object.entries(ctx.manual.document_versions).map(([v, p]) => `${v} (p.${p[0]}…${p[p.length - 1]})`).join("; ")}</p>}
      </Card>
      {a?.supported && (
        <>
          <Card>
            <h3 className="font-semibold text-white mb-3">2 · Applicable manufacturer specifications ({ctx.applicable_specifications?.length})</h3>
            <div className="overflow-x-auto"><table className="w-full text-sm"><thead className="text-left text-[11px] uppercase text-zinc-500"><tr><th className="py-1">Component</th><th>Parameter</th><th>Value</th><th>Printed p.</th><th>PDF p.</th></tr></thead>
              <tbody>{specs.map(s => (
                <tr key={s.fact_id} className="border-t border-ink-700"><td className="py-1.5">{s.component}</td><td className="text-zinc-400">{s.parameter}</td>
                  <td className="font-mono">{s.value_text}{s.unit ? ` ${s.unit}` : ""}{s.flags.length > 0 && <span className="text-amber-400" title={s.flags.join(", ")}> ⚠</span>}</td>
                  <td className="font-mono text-am-light">{s.printed_page}</td><td className="font-mono text-zinc-400">{s.pdf_page}</td></tr>))}</tbody></table></div>
            <p className="text-xs text-zinc-500 mt-2">Showing the limits the maintenance rules use; ⚠ = unit/print anomaly in the manual (declared as an assumption).</p>
          </Card>
          <Card>
            <h3 className="font-semibold text-white mb-3">3 · Brake maintenance rules loaded: {ctx.rules?.established} established, {ctx.rules?.not_established} not established by this manual</h3>
            <ul className="text-sm space-y-1">{ctx.rules?.list.map(r => <li key={r.rule_id} className={r.established ? "text-zinc-300" : "text-violet-300"}>{r.established ? "✓" : "○"} {r.requirement}</li>)}</ul>
          </Card>
          {ctx.warnings && ctx.warnings.length > 0 && <div className="space-y-2">{ctx.warnings.map((w, i) => <Notice key={i} tone="warn">⚠ {w}</Notice>)}</div>}
          <Card><h3 className="font-semibold text-white mb-1">4 · Vehicle context established</h3>
            <p className="text-sm text-zinc-300">All questions, recommendations and troubleshooting will now use <b>{ctx.vehicle_label}</b> automatically.</p></Card>
        </>
      )}
    </div>
  );
}
