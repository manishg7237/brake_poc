import { NavLink, Outlet } from "react-router-dom";
import { useVehicle } from "../hooks/VehicleContext";

const TABS = [
  { to: "/ask", label: "Ask the Brake Manual" }, { to: "/maintenance", label: "Maintenance Recommendations" },
  { to: "/troubleshooting", label: "Brake Troubleshooting" }, { to: "/sources", label: "Source Explorer" }, { to: "/status", label: "System Status" },
];

/** The vehicle dashboard shell. Only rendered after a covered vehicle has been registered. */
export default function AppLayout() {
  const { ctx } = useVehicle();
  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-ink-600 bg-ink-900">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between gap-4 flex-wrap">
          <div>
            <p className="text-[11px] tracking-[0.25em] text-am-light uppercase">Vehicle dashboard</p>
            <h1 className="text-xl font-semibold text-white">{ctx?.vehicle_label}</h1>
          </div>
          <div className="flex items-center gap-3 text-xs">
            <span className="px-3 py-1 rounded-full border border-emerald-800 text-emerald-300" title={ctx?.applicability?.notes.join(" ")}>✓ Covered by uploaded manual</span>
            <NavLink to="/vehicle" className="px-3 py-1 rounded-full border border-ink-500 text-zinc-300 hover:border-am">Edit vehicle</NavLink>
          </div>
        </div>
        <nav className="max-w-7xl mx-auto px-6 flex gap-1 overflow-x-auto">
          {TABS.map(t => (
            <NavLink key={t.to} to={t.to}
              className={({ isActive }) => `px-4 py-2.5 text-sm whitespace-nowrap border-b-2 -mb-px transition ${isActive ? "border-am text-white" : "border-transparent text-zinc-400 hover:text-zinc-200"}`}>
              {t.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-6"><Outlet /></main>
      <footer className="border-t border-ink-600 text-xs text-zinc-500 px-6 py-3 text-center">
        Recommendations come from the uploaded manufacturer manual only. Brake safety decisions must be confirmed by a qualified technician.
      </footer>
    </div>
  );
}
