import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { errMsg, getContext, getProfile, patchVehicle, registerVehicle, resetVehicle, updateVehicle } from "../services/api";
import type { VehicleContext as Ctx, VehicleProfile } from "../types/api";

interface Value {
  loading: boolean; error: string | null; ctx: Ctx | null; profile: VehicleProfile | null; acknowledged: boolean;
  register: (p: VehicleProfile) => Promise<Ctx>; update: (p: VehicleProfile) => Promise<Ctx>; patch: (patch: Record<string, unknown>) => Promise<Ctx>;
  reset: () => Promise<void>; acknowledge: () => void; refresh: () => Promise<void>;
}
const VehicleCtx = createContext<Value | null>(null);

/** Single source of truth for the registered vehicle. The dashboard is rendered only when it is registered AND covered by the manual. */
export function VehicleProvider({ children }: { children: ReactNode }) {
  const [ctx, setCtx] = useState<Ctx | null>(null);
  const [profile, setProfile] = useState<VehicleProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [acknowledged, setAck] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const c = await getContext(); setCtx(c); setError(null);
      if (c.registered) { const p = await getProfile(); setProfile(p.profile ?? null); } else setProfile(null);
      return c;
    } catch (e) { setError(errMsg(e)); return null; }
  }, []);
  useEffect(() => { refresh().then(c => { if (c?.registered && c.dashboard_enabled) setAck(true); }).finally(() => setLoading(false)); }, [refresh]);

  const apply = async (fn: () => Promise<{ context: Ctx; profile: VehicleProfile }>) => {
    const r = await fn(); setCtx({ ...r.context, profile: r.profile }); setProfile(r.profile); return r.context;
  };
  const value: Value = {
    loading, error, ctx, profile, acknowledged, refresh: async () => { await refresh(); },
    register: async p => { setAck(false); return apply(() => registerVehicle(p)); },
    update: p => apply(() => updateVehicle(p)),
    patch: patch => apply(() => patchVehicle(patch)),
    reset: async () => { await resetVehicle(); setCtx(null); setProfile(null); setAck(false); await refresh(); },
    acknowledge: () => setAck(true),
  };
  return <VehicleCtx.Provider value={value}>{children}</VehicleCtx.Provider>;
}

export function useVehicle(): Value {
  const v = useContext(VehicleCtx);
  if (!v) throw new Error("useVehicle must be used inside VehicleProvider");
  return v;
}
