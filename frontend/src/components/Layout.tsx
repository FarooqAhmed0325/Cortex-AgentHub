import clsx from "clsx";
import {
  Bot, CalendarClock, CheckSquare, ChevronDown, Cpu, GitBranch, History, LayoutDashboard, ListChecks, LogOut,
  Menu, ScrollText, Settings, Wrench, X,
} from "lucide-react";
import { useState, type ComponentType } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { Badge, BrandMark } from "./ui";

interface NavItem { to: string; label: string; icon: ComponentType<{ className?: string }>; perm: string; end?: boolean }
const NAV: { heading: string; items: NavItem[] }[] = [
  { heading: "Overview", items: [{ to: "/", label: "Dashboard", icon: LayoutDashboard, perm: "workspace:read", end: true }] },
  { heading: "Build", items: [
    { to: "/agents", label: "Agents", icon: Bot, perm: "agents:read" },
    { to: "/workflows", label: "Workflows", icon: GitBranch, perm: "workflows:read" },
    { to: "/schedules", label: "Schedules", icon: CalendarClock, perm: "schedules:read" },
    { to: "/tools", label: "Tools", icon: Wrench, perm: "tools:read" },
    { to: "/providers", label: "LLM providers", icon: Cpu, perm: "providers:read" },
  ] },
  { heading: "Operate", items: [
    { to: "/approvals", label: "Approvals", icon: CheckSquare, perm: "approvals:read" },
    { to: "/queue", label: "Task queue", icon: ListChecks, perm: "queue:read" },
    { to: "/runs", label: "Run history", icon: History, perm: "runs:read" },
    { to: "/audit", label: "Audit log", icon: ScrollText, perm: "audit:read" },
  ] },
  { heading: "Account", items: [{ to: "/settings", label: "Settings", icon: Settings, perm: "workspace:read" }] },
];

const ROLE_LABEL: Record<string, string> = { admin: "Admin", designer: "Designer", approver: "Approver", operator: "Operator" };

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useAuth();
  return (
    <nav className="app-sidebar-nav flex h-full flex-col gap-5 overflow-y-auto px-3 py-5" aria-label="Main">
      <div className="flex items-center gap-2.5 px-2 pb-1">
        <BrandMark />
        <span className="text-base font-semibold tracking-tight text-slate-950">Cortex AgentHub</span>
      </div>
      {NAV.map((group) => {
        const items = group.items.filter((i) => can(i.perm));
        if (!items.length) return null;
        return (
          <div key={group.heading}>
            <p className="mb-1.5 px-2 text-[11px] font-semibold text-slate-500">{group.heading}</p>
            <ul className="space-y-1">
              {items.map((i) => (
                <li key={i.to}>
                  <NavLink to={i.to} end={i.end} onClick={onNavigate}
                    className={({ isActive }) => clsx("app-nav-link flex min-h-10 items-center gap-3 rounded-md px-2.5 py-2 text-sm font-medium", isActive ? "app-nav-link-active" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900")}>
                    <i.icon className="h-[18px] w-[18px] shrink-0" aria-hidden /> <span>{i.label}</span>
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}

export function Layout() {
  const { me, membership, workspaceId, switchWorkspace, logout } = useAuth();
  const [drawer, setDrawer] = useState(false);
  const [menu, setMenu] = useState(false);
  const location = useLocation();

  return (
    <div className="min-h-screen min-w-0">
      <aside className="app-sidebar fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-slate-200 lg:block"><Sidebar /></aside>
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50" onClick={() => setDrawer(false)} />
          <aside className="app-sidebar absolute inset-y-0 left-0 w-[min(19rem,calc(100vw-2.5rem))] shadow-xl">
            <button aria-label="Close menu" className="absolute right-2 top-2 z-10 inline-flex h-10 w-10 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100" onClick={() => setDrawer(false)}><X className="h-5 w-5" /></button>
            <Sidebar onNavigate={() => setDrawer(false)} />
          </aside>
        </div>
      )}
      <div className="min-w-0 lg:pl-64">
        <header className="app-header sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 px-4 sm:px-6">
          <button aria-label="Open menu" className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-md text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setDrawer(true)}><Menu className="h-5 w-5" /></button>
          <div className="min-w-0 flex-1">
            {(me?.workspaces.length ?? 0) > 1 ? (
              <select aria-label="Switch workspace" value={workspaceId ?? ""} onChange={(e) => switchWorkspace(e.target.value)}
                className="app-workspace-select ui-control max-w-full rounded-md border-0 bg-slate-50 py-1.5 pl-3 pr-8 text-sm font-medium text-slate-800 ring-1 ring-inset ring-slate-200">
                {me?.workspaces.map((w) => <option key={w.workspace_id} value={w.workspace_id}>{w.workspace_name}</option>)}
              </select>
            ) : <span className="truncate text-sm font-medium text-slate-800">{membership?.workspace_name}</span>}
          </div>
          <div className="hidden gap-1 sm:flex">{membership?.roles.map((r) => <Badge key={r} tone="indigo">{ROLE_LABEL[r] ?? r}</Badge>)}</div>
          <div className="relative">
            <button onClick={() => setMenu((m) => !m)} aria-haspopup="menu" aria-expanded={menu} className="flex min-h-10 items-center gap-2 rounded-md px-2 py-1.5 text-sm text-slate-700 hover:bg-slate-100">
              <span className="app-avatar flex h-8 w-8 items-center justify-center rounded-full text-xs font-semibold">{me?.user.full_name.slice(0, 1).toUpperCase()}</span>
              <span className="hidden max-w-[10rem] truncate sm:inline">{me?.user.full_name}</span><ChevronDown className="h-4 w-4 text-slate-400" aria-hidden />
            </button>
            {menu && (
              <div role="menu" className="absolute right-0 mt-1 w-56 rounded-md bg-white py-1 shadow-lg ring-1 ring-slate-200" onMouseLeave={() => setMenu(false)}>
                <p className="truncate px-3 py-2 text-xs text-slate-500">{me?.user.email}</p>
                <button role="menuitem" onClick={() => { setMenu(false); void logout(); }} className="flex w-full items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"><LogOut className="h-4 w-4" aria-hidden /> Sign out</button>
              </div>
            )}
          </div>
        </header>
        <main className="app-main mx-auto min-h-[calc(100vh-4rem)] min-w-0 max-w-7xl overflow-x-clip px-4 py-5 sm:px-6 sm:py-6" key={location.pathname.split("/")[1]}><Outlet /></main>
      </div>
    </div>
  );
}
