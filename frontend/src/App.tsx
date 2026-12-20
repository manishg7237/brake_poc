import { Navigate, Route, Routes } from "react-router-dom";
import { Spinner } from "./components/ui";
import { useVehicle } from "./hooks/VehicleContext";
import AppLayout from "./layouts/AppLayout";
import AskManualPage from "./pages/AskManualPage";
import MaintenancePage from "./pages/MaintenancePage";
import RegistrationPage from "./pages/RegistrationPage";
import SourceExplorerPage from "./pages/SourceExplorerPage";
import SystemStatusPage from "./pages/SystemStatusPage";
import TroubleshootingPage from "./pages/TroubleshootingPage";
import VehicleEditPage from "./pages/VehicleEditPage";

export default function App() {
  const { loading, ctx, acknowledged } = useVehicle();
  if (loading) return <div className="p-10"><Spinner label="Loading…" /></div>;
  // Vehicle-first gate: no dashboard route exists until a covered vehicle is registered and its context acknowledged.
  if (!ctx?.registered || !ctx.dashboard_enabled || !acknowledged) return <RegistrationPage />;
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Navigate to="/ask" replace />} />
        <Route path="/ask" element={<AskManualPage />} />
        <Route path="/maintenance" element={<MaintenancePage />} />
        <Route path="/troubleshooting" element={<TroubleshootingPage />} />
        <Route path="/sources" element={<SourceExplorerPage />} />
        <Route path="/status" element={<SystemStatusPage />} />
        <Route path="/vehicle" element={<VehicleEditPage />} />
        <Route path="*" element={<Navigate to="/ask" replace />} />
      </Route>
    </Routes>
  );
}
