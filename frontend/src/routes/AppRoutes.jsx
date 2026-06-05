import { useState } from "react";
import { BrowserRouter as Router, Routes, Route, Outlet, useOutletContext } from "react-router-dom";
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
  const { handleUploadContinue } = useOutletContext();
  return <Dashboard onUploadContinue={handleUploadContinue} />;
}

export default function AppRoutes() {
  return (
    <Router>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<DashboardWithContext />} />
          <Route path="/extraction" element={<Extraction />} />
          <Route path="/completed" element={<CompletedDetails />} />
        </Route>
      </Routes>
    </Router>
  );
}
