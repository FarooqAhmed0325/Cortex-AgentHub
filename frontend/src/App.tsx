import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Alert, Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import AgentEditor from "./pages/AgentEditor";
import Agents from "./pages/Agents";
import Approvals from "./pages/Approvals";
import Audit from "./pages/Audit";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import Dashboard from "./pages/Dashboard";
import Providers from "./pages/Providers";
import RunDetail from "./pages/RunDetail";
import Runs from "./pages/Runs";
import Schedules from "./pages/Schedules";
import Settings from "./pages/Settings";
import TaskQueue from "./pages/TaskQueue";
import Tools from "./pages/Tools";
import WorkflowBuilder from "./pages/WorkflowBuilder";
import WorkflowDetail from "./pages/WorkflowDetail";
import Workflows from "./pages/Workflows";

function RequireAuth() {
  const { status } = useAuth();
  const loc = useLocation();
  if (status === "loading") return <div className="flex h-screen items-center justify-center"><Spinner /></div>;
  if (status === "anonymous") return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <Layout />;
}

/** UI guard only; the API enforces the same permission server-side. */
function Guard({ perm, children }: { perm: string; children: ReactNode }) {
  const { can } = useAuth();
  return can(perm) ? <>{children}</> : <Alert tone="red" title="Access denied">Your role does not include access to this page.</Alert>;
}

function Anonymous({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  return status === "authenticated" ? <Navigate to="/" replace /> : <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Anonymous><LoginPage /></Anonymous>} />
      <Route path="/register" element={<Anonymous><RegisterPage /></Anonymous>} />
      <Route element={<RequireAuth />}>
        <Route index element={<Dashboard />} />
        <Route path="agents" element={<Guard perm="agents:read"><Agents /></Guard>} />
        <Route path="agents/new" element={<Guard perm="agents:write"><AgentEditor /></Guard>} />
        <Route path="agents/:id" element={<Guard perm="agents:read"><AgentEditor /></Guard>} />
        <Route path="tools" element={<Guard perm="tools:read"><Tools /></Guard>} />
        <Route path="providers" element={<Guard perm="providers:read"><Providers /></Guard>} />
        <Route path="workflows" element={<Guard perm="workflows:read"><Workflows /></Guard>} />
        <Route path="workflows/:id" element={<Guard perm="workflows:read"><WorkflowDetail /></Guard>} />
        <Route path="workflows/:id/edit" element={<Guard perm="workflows:write"><WorkflowBuilder /></Guard>} />
        <Route path="schedules" element={<Guard perm="schedules:read"><Schedules /></Guard>} />
        <Route path="runs" element={<Guard perm="runs:read"><Runs /></Guard>} />
        <Route path="runs/:id" element={<Guard perm="runs:read"><RunDetail /></Guard>} />
        <Route path="queue" element={<Guard perm="queue:read"><TaskQueue /></Guard>} />
        <Route path="approvals" element={<Guard perm="approvals:read"><Approvals /></Guard>} />
        <Route path="audit" element={<Guard perm="audit:read"><Audit /></Guard>} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
