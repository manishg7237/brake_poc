import type { ReactNode } from "react";
import type { Citation, Status } from "../types/api";

export const STATUS_STYLE: Record<Status, { label: string; cls: string }> = {
  URGENT_PROFESSIONAL_INSPECTION: { label: "Urgent – professional inspection", cls: "bg-red-950/60 text-red-300 border-red-800" },
  DUE: { label: "Due", cls: "bg-amber-950/60 text-amber-300 border-amber-800" },
  INSPECTION_REQUIRED: { label: "Inspection required", cls: "bg-orange-950/50 text-orange-300 border-orange-800" },
  UPCOMING: { label: "Upcoming", cls: "bg-sky-950/60 text-sky-300 border-sky-800" },
  INSUFFICIENT_INFORMATION: { label: "Insufficient information", cls: "bg-violet-950/50 text-violet-300 border-violet-800" },
  NOT_DUE: { label: "Not due (on available information)", cls: "bg-emerald-950/50 text-emerald-300 border-emerald-800" },
};

export function StatusBadge({ status }: { status: Status }) {
  const s = STATUS_STYLE[status];
  return <span className={`inline-block text-xs font-semibold px-2.5 py-1 rounded-full border ${s.cls}`}>{s.label}</span>;
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`bg-ink-800 border border-ink-600 rounded-xl p-5 ${className}`}>{children}</section>;
}

export function Title({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="mb-4">
      <h2 className="text-lg font-semibold text-white tracking-tight">{children}</h2>
      {sub && <p className="text-sm text-zinc-400 mt-0.5">{sub}</p>}
    </div>
  );
}

export function Button({ children, variant = "primary", ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  const base = "inline-flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition disabled:opacity-40 disabled:cursor-not-allowed";
  const v = variant === "primary" ? "bg-am hover:bg-am-light text-ink-950" : "border border-ink-500 hover:border-am text-zinc-200";
  return <button {...p} className={`${base} ${v} ${p.className ?? ""}`}>{children}</button>;
}

export function Spinner({ label = "Working…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 text-sm text-zinc-400 py-3" role="status">
      <span className="h-4 w-4 rounded-full border-2 border-am border-t-transparent animate-spin" />{label}
    </div>
  );
}

export function ErrorBanner({ message, onClose }: { message: string | null; onClose?: () => void }) {
  if (!message) return null;
  return (
    <div className="bg-red-950/50 border border-red-800 text-red-200 text-sm rounded-md px-4 py-3 flex justify-between gap-4" role="alert">
      <span>{message}</span>{onClose && <button onClick={onClose} className="text-red-300 hover:text-white">✕</button>}
    </div>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "ok"; children: ReactNode }) {
  const c = { info: "border-ink-500 bg-ink-900 text-zinc-300", warn: "border-amber-800 bg-amber-950/40 text-amber-200", ok: "border-emerald-800 bg-emerald-950/40 text-emerald-200" }[tone];
  return <div className={`border rounded-md px-4 py-3 text-sm ${c}`}>{children}</div>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="text-center border border-dashed border-ink-600 rounded-xl py-12 px-6">
      <p className="text-zinc-300 font-medium">{title}</p>
      {children && <p className="text-sm text-zinc-500 mt-1 max-w-xl mx-auto">{children}</p>}
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return <div className="flex flex-col gap-1.5"><label>{label}</label>{children}{hint && <span className="text-xs text-zinc-500">{hint}</span>}</div>;
}

export function PageBadge({ c }: { c: Citation }) {
  return (
    <span className="inline-flex gap-1 text-[11px] font-mono">
      <span className="px-1.5 py-0.5 rounded bg-am-dark/40 text-am-light border border-am-dark" title="Page number printed in the manual">p.{c.printed_page ?? "?"}</span>
      <span className="px-1.5 py-0.5 rounded bg-ink-700 text-zinc-300 border border-ink-500" title="Page number in the uploaded PDF file">PDF {c.pdf_page ?? "?"}</span>
    </span>
  );
}

export function CitationCard({ c, id }: { c: Citation; id?: string }) {
  return (
    <div className="border border-ink-600 rounded-lg p-3 bg-ink-900 text-sm" id={id}>
      <div className="flex flex-wrap items-center gap-2 mb-2">
        {c.citation_id && <span className="text-xs font-semibold text-am-light">[{c.citation_id}]</span>}
        <PageBadge c={c} />
        {c.section && <span className="text-[11px] text-zinc-400">section {c.section}</span>}
        {c.content_type && <span className="text-[11px] px-1.5 py-0.5 rounded bg-ink-700 text-zinc-400">{c.content_type}</span>}
      </div>
      <p className="text-zinc-300 whitespace-pre-wrap leading-relaxed">{c.text}</p>
      <p className="text-[11px] text-zinc-500 mt-2">{c.subsystem}{c.document_version ? ` · ${c.document_version}` : ""}{c.source_document ? ` · ${c.source_document}` : ""}
        {c.also_on_pages?.length ? ` · same text also on p.${c.also_on_pages.join(", ")}` : ""}</p>
      {c.flags && c.flags.length > 0 && <p className="text-[11px] text-amber-400 mt-1">⚠ {c.flags.join(", ")}</p>}
    </div>
  );
}
