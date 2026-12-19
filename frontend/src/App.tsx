import { Loader2 } from "lucide-react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { useAuth } from "./lib/auth";
import Audit from "./pages/Audit";
import Dashboard from "./pages/Dashboard";
import Evaluation from "./pages/Evaluation";
import Jobs from "./pages/Jobs";
import Login from "./pages/Login";
import Models from "./pages/Models";
import Pipeline from "./pages/Pipeline";
import Ranking from "./pages/Ranking";
import Settings from "./pages/Settings";
import Traces from "./pages/Traces";
import UploadPage from "./pages/Upload";

export default function App() {
  const { user, loading } = useAuth();
  if (loading)
    return (
      <div className="grid min-h-screen place-items-center">
        <Loader2 className="h-8 w-8 animate-spin text-pink-300" aria-label="Loading" />
      </div>
    );
  if (!user)
    return (
      <Routes>
        <Route path="*" element={<Login />} />
      </Routes>
    );
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/jobs" element={<Jobs />} />
        <Route path="/upload" element={<UploadPage />} />
        <Route path="/ranking" element={<Ranking />} />
        <Route path="/pipeline" element={<Pipeline />} />
        <Route path="/traces" element={<Traces />} />
        <Route path="/models" element={<Models />} />
        <Route path="/evaluation" element={<Evaluation />} />
        <Route path="/audit" element={<Audit />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}
