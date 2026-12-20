import { useState } from "react";
import ContextSummary from "../components/ContextSummary";
import VehicleForm, { EMPTY_VEHICLE } from "../components/VehicleForm";
import { Button, ErrorBanner, Notice, Spinner } from "../components/ui";
import { useVehicle } from "../hooks/VehicleContext";
import { errMsg } from "../services/api";
import type { VehicleProfile } from "../types/api";

/** Steps 1 & 2 of the vehicle-first workflow. Nothing else in the application is reachable until this completes. */
export default function RegistrationPage() {
  const { ctx, profile, register, acknowledge, error: loadError } = useVehicle();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showResult, setShowResult] = useState(false);

  async function submit(p: VehicleProfile) {
    setBusy(true); setError(null);
    try { await register(p); setShowResult(true); } catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  }
  const covered = !!ctx?.dashboard_enabled;

  return (
    <div className="min-h-screen">
      <header className="border-b border-ink-600 bg-ink-900"><div className="max-w-4xl mx-auto px-6 py-5">
        <p className="text-[11px] tracking-[0.25em] text-am-light uppercase">Aston Martin · Brake Maintenance &amp; Troubleshooting Assistant</p>
        <h1 className="text-2xl font-semibold text-white mt-1">{showResult ? "Step 2 · Vehicle context" : "Step 1 · Register your vehicle"}</h1>
        <p className="text-sm text-zinc-400 mt-1">{showResult ? "The system validated your vehicle against the uploaded workshop manual." : "Everything in this application is specific to your vehicle, so we start here."}</p>
      </div></header>
      <main className="max-w-4xl mx-auto px-6 py-6 space-y-5">
        <ErrorBanner message={error || loadError} onClose={() => setError(null)} />
        {busy && <><Spinner label="Validating the vehicle against the manual and loading its brake rules… (the first run also processes the manual, ≈30 s)" /></>}
        {!busy && !showResult && (
          <>
            {ctx && ctx.manual_ready === false && <Notice tone="info">The workshop manual will be processed automatically when you register ({ctx.manual_pdfs?.join(", ") || "no PDF found in data/source/ — add it first"}).</Notice>}
            <VehicleForm initial={profile ?? EMPTY_VEHICLE} mode="register" submitLabel="Register vehicle & initialise context" busy={busy} onSubmit={submit} />
          </>
        )}
        {!busy && showResult && ctx && (
          <>
            <ContextSummary ctx={ctx} />
            <div className="flex gap-3">
              {covered ? <Button onClick={acknowledge}>Open vehicle dashboard →</Button> : <Button variant="ghost" onClick={() => setShowResult(false)}>← Change vehicle details</Button>}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
