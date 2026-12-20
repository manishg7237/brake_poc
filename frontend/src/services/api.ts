import axios, { AxiosError } from "axios";
import type { RegisterResponse, VehicleContext, AskResponse, EvalRun, EvaluateResponse, ExtractionReport, ProfileResponse, SearchResponse, SystemStatus, TableRec, TroubleResponse, VehicleProfile } from "../types/api";

export const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || "/api", timeout: 180_000 });

export function errMsg(e: unknown): string {
  const ae = e as AxiosError<{ detail?: unknown }>;
  if (ae.response) {
    const d = ae.response.data?.detail;
    if (typeof d === "string") return `${d} (HTTP ${ae.response.status})`;
    if (Array.isArray(d)) return d.map((x: { loc?: string[]; msg?: string }) => `${(x.loc ?? []).slice(1).join(".")}: ${x.msg}`).join("; ");
    return `Request failed (HTTP ${ae.response.status})`;
  }
  if (ae.request) return "Cannot reach the backend. Is FastAPI running (uvicorn backend.main:app) and is VITE_API_BASE_URL correct?";
  return (e as Error).message ?? "Unknown error";
}

export const getProfile = () => api.get<ProfileResponse>("/vehicle/profile").then(r => r.data);
export const getContext = () => api.get<VehicleContext>("/vehicle/context").then(r => r.data);
export const registerVehicle = (p: VehicleProfile) => api.post<RegisterResponse>("/vehicle/register", p).then(r => r.data);
export const updateVehicle = (p: VehicleProfile) => api.post<RegisterResponse>("/vehicle/profile", p).then(r => r.data);
export const patchVehicle = (patch: Record<string, unknown>) => api.patch<RegisterResponse>("/vehicle/profile", patch).then(r => r.data);
export const resetVehicle = () => api.delete("/vehicle").then(r => r.data);
export const askManual = (question: string, history: { role: string; content: string }[], subsystem?: string) =>
  api.post<AskResponse>("/manual/ask", { question, history, subsystem: subsystem || null }).then(r => r.data);
export const evaluate = (narrative: boolean) => api.post<EvaluateResponse>("/maintenance/evaluate", { narrative }).then(r => r.data);
export const troubleshoot = (symptoms: string) => api.post<TroubleResponse>("/troubleshooting/ask", { symptoms }).then(r => r.data);
export const searchSources = (q: string, subsystem?: string, content_type?: string) =>
  api.get<SearchResponse>("/sources/search", { params: { q, limit: 10, subsystem: subsystem || undefined, content_type: content_type || undefined } }).then(r => r.data);
export const getTables = (pdf_page?: number) => api.get<TableRec[]>("/sources/tables", { params: { pdf_page } }).then(r => r.data);
export const getStatus = () => api.get<SystemStatus>("/system/status").then(r => r.data);
export const getReport = () => api.get<ExtractionReport>("/ingestion/report").then(r => r.data);
export const processPdf = (force: boolean) => api.post("/ingestion/process", { force }).then(r => r.data);
export const uploadPdf = (file: File) => { const f = new FormData(); f.append("file", file); return api.post("/ingestion/upload", f).then(r => r.data); };
export const runEvaluation = () => api.post<EvalRun>("/evaluation/run").then(r => r.data);
export const latestEvaluation = () => api.get<{ ran_at: string } & EvalRun>("/evaluation/latest").then(r => r.data);
