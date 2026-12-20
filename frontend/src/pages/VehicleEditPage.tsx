import { useState } from "react";
import { useNavigate } from "react-router-dom";
import ContextSummary from "../components/ContextSummary";
import VehicleForm from "../components/VehicleForm";
import { Button, ErrorBanner, Notice, Spinner, Title } from "../components/ui";
import { useVehicle } from "../hooks/VehicleContext";
import { errMsg } from "../services/api";
import type { VehicleProfile } from "../types/api";

export default function VehicleEditPage() {
  const { profile, ctx, update, reset } = useVehicle();
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  if (!profile) return <Spinner />;

  async function submit(p: VehicleProfile) {
    setBusy(true); setError(null); setSaved(false);
    try { await update(p); setSaved(true); } catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  }
  return (
    <div className="space-y-6">
      <Title sub="Update the registered vehicle. Saving re-validates it against the manual and re-initialises the vehicle context.">Edit vehicle</Title>
      <ErrorBanner message={error} onClose={() => setError(null)} />
      {saved && <Notice tone="ok">✓ Vehicle updated and context re-initialised. <button className="underline" onClick={() => nav("/ask")}>Go to the dashboard →</button></Notice>}
      {busy && <Spinner label="Re-initialising vehicle context…" />}
      <VehicleForm key={ctx?.initialized_at} initial={profile} mode="edit" submitLabel="Save changes" busy={busy} onSubmit={submit} />
      {saved && ctx && <ContextSummary ctx={ctx} />}
      <div className="pt-4 border-t border-ink-700"><Button variant="ghost" onClick={async () => { if (confirm("Remove this vehicle and register a different one?")) await reset(); }}>Register a different vehicle</Button></div>
    </div>
  );
}
