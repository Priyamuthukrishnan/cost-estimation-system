import { useState } from "react";
import { BrowserRouter as Router, Routes, Route, Outlet, useOutletContext, Navigate } from "react-router-dom";
import Dashboard from "../pages/Dashboard";
import Extraction from "../pages/Extraction";
import CompletedDetails from "../pages/CompletedDetails";

// Layout component to share state via Outlet context
function Layout() {
  const [bomFile, setBomFile] = useState(null);
  const [cadFile, setCadFile] = useState(null);
  const [rfqId, setRfqId] = useState(null);

  const handleUploadContinue = (files, result) => {
    setBomFile(files.bomFile);
    setCadFile(files.cadFile);
    if (result?.rfq?.id) {
      setRfqId(result.rfq.id);
    }
  };

  return (
    <div className="min-h-screen bg-muted">
      <Outlet context={{ bomFile, setBomFile, cadFile, setCadFile, rfqId, setRfqId, handleUploadContinue }} />
    </div>
  );
}

function DashboardWithContext() {
  const { handleUploadContinue, rfqId } = useOutletContext();
  return <Dashboard onUploadContinue={handleUploadContinue} currentRfqId={rfqId} />;//
}

export default function AppRoutes() {
  return (
    <Router>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Navigate replace to="/dashboard" />} />
          <Route path="dashboard" element={<DashboardWithContext />} />
          <Route path="rfq/:rfqId/extraction" element={<Extraction />} />
          <Route path="rfq/:rfqId/completed" element={<CompletedDetails />} />
          <Route path="*" element={<Navigate replace to="/dashboard" />} />
        </Route>
      </Routes>
    </Router>
  );
}
