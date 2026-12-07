import { Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import Overview from "./pages/Overview";
import Infrastructure from "./pages/Infrastructure";
import ServiceDetail from "./pages/ServiceDetail";
import Predictions from "./pages/Predictions";
import Incidents from "./pages/Incidents";
import SelfHealing from "./pages/SelfHealing";
import Metrics from "./pages/Metrics";
import Settings from "./pages/Settings";
import ComingSoon from "./pages/ComingSoon";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Overview />} />
        <Route path="infrastructure" element={<Infrastructure />} />
        <Route path="infrastructure/:serviceId" element={<ServiceDetail />} />
        <Route path="predictions" element={<Predictions />} />
        <Route path="incidents" element={<Incidents />} />
        <Route path="self-healing" element={<SelfHealing />} />
        <Route path="metrics" element={<Metrics />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<ComingSoon title="Page not found" milestone="no milestone" />} />
      </Route>
    </Routes>
  );
}
