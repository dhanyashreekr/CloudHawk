import { Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import Overview from "./pages/Overview";
import ComingSoon from "./pages/ComingSoon";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Overview />} />
        <Route path="infrastructure" element={<ComingSoon title="Infrastructure" milestone="Milestone 2-3" />} />
        <Route path="predictions" element={<ComingSoon title="AI Predictions" milestone="Milestone 4" />} />
        <Route path="incidents" element={<ComingSoon title="Incidents" milestone="Milestone 5-6" />} />
        <Route path="self-healing" element={<ComingSoon title="Self-Healing" milestone="Milestone 5-6" />} />
        <Route path="metrics" element={<ComingSoon title="Metrics" milestone="Milestone 3-6" />} />
        <Route path="settings" element={<ComingSoon title="Settings" milestone="Milestone 6" />} />
        <Route path="*" element={<ComingSoon title="Page not found" milestone="no milestone" />} />
      </Route>
    </Routes>
  );
}
