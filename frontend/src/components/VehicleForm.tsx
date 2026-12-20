import { useState } from "react";
import type { Measurements, ServiceEntry, VehicleProfile } from "../types/api";
import { Button, Card, Field } from "./ui";

export const EMPTY_VEHICLE: VehicleProfile = { manufacturer: "Aston Martin", model: "V8 Vantage", service_history: [], measurements: {} };
const num = (v: string): number | null => (v.trim() === "" ? null : Number(v));
const txt = (v: string): string | null => (v.trim() === "" ? null : v);
const MEAS: { k: keyof Measurements; label: string; unit: string }[] = [
  { k: "front_disc_thickness_mm", label: "Front disc thickness", unit: "mm" }, { k: "rear_disc_thickness_mm", label: "Rear disc thickness", unit: "mm" },
  { k: "front_pad_lining_mm", label: "Front pad lining", unit: "mm" }, { k: "rear_pad_lining_mm", label: "Rear pad lining", unit: "mm" },
  { k: "handbrake_pad_lining_mm", label: "Handbrake pad lining", unit: "mm" }, { k: "front_disc_runout_um", label: "Front disc runout", unit: "μm" },
  { k: "rear_disc_runout_um", label: "Rear disc runout", unit: "μm" }, { k: "handbrake_lever_clicks", label: "Handbrake lever clicks", unit: "clicks" },
];

/** mode="register": the Step-1 fields only. mode="edit": adds usage context, measurements and symptoms. */
export default function VehicleForm({ initial, mode, submitLabel, busy, onSubmit }: {
  initial: VehicleProfile; mode: "register" | "edit"; submitLabel: string; busy: boolean; onSubmit: (p: VehicleProfile) => void;
}) {
  const [p, setP] = useState<VehicleProfile>({ ...EMPTY_VEHICLE, ...initial, measurements: initial.measurements ?? {}, service_history: initial.service_history ?? [] });
  const set = <K extends keyof VehicleProfile>(k: K, v: VehicleProfile[K]) => setP(prev => ({ ...prev, [k]: v }));
  const setM = (k: keyof Measurements, v: number | null) => setP(prev => ({ ...prev, measurements: { ...prev.measurements, [k]: v } }));
  const setH = (i: number, patch: Partial<ServiceEntry>) => set("service_history", p.service_history.map((h, j) => (j === i ? { ...h, ...patch } : h)));
  const valid = p.manufacturer.trim() !== "" && p.model.trim() !== "" && p.manufacturing_year != null && p.mileage_km != null;

  return (
    <form className="space-y-6" onSubmit={e => { e.preventDefault(); if (valid) onSubmit(p); }}>
      <Card>
        <h3 className="font-medium text-white mb-4">Vehicle</h3>
        <div className="grid md:grid-cols-3 gap-4">
          <Field label="Manufacturer *"><input required value={p.manufacturer} onChange={e => set("manufacturer", e.target.value)} /></Field>
          <Field label="Model *"><input required value={p.model} onChange={e => set("model", e.target.value)} /></Field>
          <Field label="Model variant"><input placeholder="e.g. Coupe, Roadster, S" value={p.variant ?? ""} onChange={e => set("variant", txt(e.target.value))} /></Field>
          <Field label="Manufacturing year *"><input required type="number" min={1990} max={2100} value={p.manufacturing_year ?? ""} onChange={e => set("manufacturing_year", num(e.target.value))} /></Field>
          <Field label="Current mileage (km) *"><input required type="number" min={0} value={p.mileage_km ?? ""} onChange={e => set("mileage_km", num(e.target.value))} /></Field>
          <Field label="VIN (optional)" hint="A VIN does not provide ownership or mileage."><input maxLength={17} value={p.vin ?? ""} onChange={e => set("vin", txt(e.target.value))} /></Field>
        </div>
      </Card>

      <Card>
        <h3 className="font-medium text-white mb-1">Available service history</h3>
        <p className="text-xs text-zinc-500 mb-4">Optional. Unknown history is never treated as missed maintenance.</p>
        <div className="grid md:grid-cols-2 gap-4">
          <Field label="Last service date"><input type="date" value={p.last_service_date ?? ""} onChange={e => set("last_service_date", txt(e.target.value))} /></Field>
          <Field label="Mileage at last service (km)"><input type="number" min={0} value={p.last_service_mileage_km ?? ""} onChange={e => set("last_service_mileage_km", num(e.target.value))} /></Field>
        </div>
        <div className="mt-4 space-y-2">
          {p.service_history.map((h, i) => (
            <div key={i} className="grid md:grid-cols-[150px_150px_1fr_40px] gap-2">
              <input type="date" value={h.date ?? ""} onChange={e => setH(i, { date: txt(e.target.value) })} />
              <input type="number" placeholder="km" value={h.mileage_km ?? ""} onChange={e => setH(i, { mileage_km: num(e.target.value) })} />
              <input placeholder="What was done" value={h.description} onChange={e => setH(i, { description: e.target.value })} />
              <button type="button" className="text-zinc-500 hover:text-red-400" aria-label="Remove entry" onClick={() => set("service_history", p.service_history.filter((_, j) => j !== i))}>✕</button>
            </div>))}
          <Button type="button" variant="ghost" onClick={() => set("service_history", [...p.service_history, { date: null, mileage_km: null, description: "" }])}>+ Add earlier service entry</Button>
        </div>
      </Card>

      <Card>
        <h3 className="font-medium text-white mb-1">Previous component replacement details</h3>
        <p className="text-xs text-zinc-500 mb-4">Optional – dates of the last replacement of each item.</p>
        <div className="grid md:grid-cols-3 gap-4">
          <Field label="Brake fluid last replaced"><input type="date" value={p.last_brake_fluid_date ?? ""} onChange={e => set("last_brake_fluid_date", txt(e.target.value))} /></Field>
          <Field label="Brake pads last replaced"><input type="date" value={p.last_brake_pad_date ?? ""} onChange={e => set("last_brake_pad_date", txt(e.target.value))} /></Field>
          <Field label="Brake discs last replaced"><input type="date" value={p.last_brake_disc_date ?? ""} onChange={e => set("last_brake_disc_date", txt(e.target.value))} /></Field>
        </div>
      </Card>

      {mode === "edit" && (
        <>
          <Card>
            <h3 className="font-medium text-white mb-1">Ownership &amp; usage context</h3>
            <p className="text-xs text-zinc-500 mb-4">Recorded for the advisor. The manual does not vary any brake requirement by ownership or usage, so these never change a recommendation.</p>
            <div className="grid md:grid-cols-4 gap-4">
              <Field label="Previous owners"><input type="number" min={0} value={p.previous_owners ?? ""} onChange={e => set("previous_owners", num(e.target.value))} /></Field>
              <Field label="Drivers"><select value={p.driver_usage ?? ""} onChange={e => set("driver_usage", (e.target.value || null) as VehicleProfile["driver_usage"])}>
                <option value="">Unknown</option><option value="single">Single driver</option><option value="multiple">Multiple drivers</option></select></Field>
              <Field label="Usage"><select value={p.usage_type ?? ""} onChange={e => set("usage_type", (e.target.value || null) as VehicleProfile["usage_type"])}>
                <option value="">Unknown</option><option value="private">Private</option><option value="commercial">Commercial</option></select></Field>
              <Field label="Driving conditions"><input value={p.driving_conditions ?? ""} onChange={e => set("driving_conditions", txt(e.target.value))} /></Field>
            </div>
          </Card>
          <Card>
            <h3 className="font-medium text-white mb-1">Inspection measurements</h3>
            <p className="text-xs text-zinc-500 mb-4">Actual workshop measurements, compared with the printed manufacturer limits.</p>
            <div className="grid md:grid-cols-4 gap-4">
              {MEAS.map(m => <Field key={m.k} label={`${m.label} (${m.unit})`}><input type="number" step="0.01" min={0} value={p.measurements[m.k] ?? ""} onChange={e => setM(m.k, num(e.target.value))} /></Field>)}
            </div>
          </Card>
          <Card>
            <h3 className="font-medium text-white mb-3">Current brake-related symptoms</h3>
            <textarea rows={2} value={p.symptoms ?? ""} onChange={e => set("symptoms", txt(e.target.value))} placeholder="e.g. squeaking noise from the rear brakes" />
          </Card>
        </>
      )}
      <Button type="submit" disabled={busy || !valid}>{busy ? "Initialising vehicle context…" : submitLabel}</Button>
    </form>
  );
}
