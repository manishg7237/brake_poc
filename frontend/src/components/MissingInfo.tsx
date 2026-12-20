import { useState } from "react";
import { useVehicle } from "../hooks/VehicleContext";
import { errMsg } from "../services/api";
import type { NeedInfo } from "../types/api";
import { Button, ErrorBanner } from "./ui";

/** Asks only for the missing items, saves them to the registered vehicle (PATCH) and lets the caller re-run. */
export default function MissingInfo({ needs, onSaved, title, compact = false }: { needs: NeedInfo[]; onSaved: () => void; title?: string; compact?: boolean }) {
  const { patch } = useVehicle();
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (needs.length === 0) return null;
  const blocking = needs.some(n => n.blocking);

  async function save() {
    const body: Record<string, unknown> = {};
    for (const n of needs) { const v = vals[n.field]; if (v !== undefined && v !== "") body[n.field] = n.input === "number" ? Number(v) : v; }
    if (Object.keys(body).length === 0) { setError("Enter at least one value."); return; }
    setBusy(true); setError(null);
    try { await patch(body); setVals({}); onSaved(); } catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  }
  return (
    <div className={`border rounded-xl p-4 ${blocking ? "border-violet-700 bg-violet-950/30" : "border-ink-500 bg-ink-900"}`}>
      <p className="text-sm font-semibold text-white">{title ?? (blocking ? "I need a little more information about your vehicle" : "Add this to personalise the result")}</p>
      {!compact && <p className="text-xs text-zinc-400 mt-0.5 mb-3">Fill in what you know — these are saved to your registered vehicle, so you won't be asked again.</p>}
      <div className="grid md:grid-cols-2 gap-3 mt-2">
        {needs.map(n => (
          <div key={n.field} className="flex flex-col gap-1">
            <label className="!normal-case !tracking-normal">{n.label}</label>
            <input type={n.input} step={n.input === "number" ? "0.01" : undefined} min={n.input === "number" ? 0 : undefined} value={vals[n.field] ?? ""}
              onChange={e => setVals(v => ({ ...v, [n.field]: e.target.value }))} />
            <span className="text-[11px] text-zinc-500">{n.why}</span>
          </div>))}
      </div>
      <div className="mt-3"><ErrorBanner message={error} /></div>
      <Button className="mt-3" onClick={save} disabled={busy}>{busy ? "Saving…" : "Save to my vehicle"}</Button>
    </div>
  );
}
