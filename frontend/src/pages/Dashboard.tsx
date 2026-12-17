import { useQuery } from "@tanstack/react-query";
import { Bot, CheckCircle2, GitBranch, Play } from "lucide-react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, ErrorState, MockBadge, PageHeader, Spinner, Stat, StatusBadge, Table, td, th } from "../components/ui";
import { get } from "../lib/api";
import { useAuth } from "../lib/auth";
import { timeAgo } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Dashboard as DashboardData } from "../lib/types";

function RunsChart({ data }: { data: DashboardData["runs_by_day"] }) {
  const max = Math.max(1, ...data.map((d) => d.total));
  return (
    <div className="flex h-40 items-end gap-2" role="img" aria-label="Runs per day for the last 7 days">
      {data.map((d) => (
        <div key={d.date} className="flex flex-1 flex-col items-center gap-1">
          <div className="flex w-full flex-1 flex-col justify-end" title={`${d.date}: ${d.total} runs (${d.completed} completed, ${d.failed} failed)`}>
            <div className="w-full rounded-t bg-red-400" style={{ height: `${(d.failed / max) * 100}%` }} />
            <div className="w-full bg-emerald-500" style={{ height: `${(d.completed / max) * 100}%` }} />
            <div className="w-full rounded-t bg-slate-300" style={{ height: `${((d.total - d.completed - d.failed) / max) * 100}%` }} />
          </div>
          <span className="text-[10px] text-slate-400">{new Date(d.date + "T00:00").toLocaleDateString(undefined, { weekday: "short" })}</span>
        </div>
      ))}
    </div>
  );
}

export default function Dashboard() {
  const ws = useWs();
  const { can } = useAuth();
  const q = useQuery({ queryKey: [ws, "dashboard"], queryFn: () => get<DashboardData>("/dashboard"), refetchInterval: 5000 });
  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const d = q.data!;
  const active = d.counts.pending + d.counts.queued + d.counts.running;
  const empty = d.agents === 0 || d.workflows === 0;

  return (
    <>
      <PageHeader title="Dashboard" description="Workflow activity across your workspace." actions={can("workflows:read") && <Link to="/workflows"><Button><Play className="h-4 w-4" aria-hidden />Run a workflow</Button></Link>} />
      {empty && can("agents:write") && (
        <Card className="mb-6 p-5">
          <h2 className="text-sm font-semibold text-slate-900">Get started</h2>
          <ol className="mt-3 space-y-2 text-sm">
            <li className="flex items-center gap-2"><CheckCircle2 className={d.agents ? "h-4 w-4 text-emerald-500" : "h-4 w-4 text-slate-300"} aria-hidden /><Link to="/agents/new" className="text-indigo-600 hover:underline">Create an agent</Link> and choose its instructions, provider and tools</li>
            <li className="flex items-center gap-2"><CheckCircle2 className={d.workflows ? "h-4 w-4 text-emerald-500" : "h-4 w-4 text-slate-300"} aria-hidden /><Link to="/workflows" className="text-indigo-600 hover:underline">Build a workflow</Link> that chains agents (add a human approval step if you like)</li>
            <li className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-slate-300" aria-hidden />Publish it and run it. Watch progress live under Run history.</li>
          </ol>
        </Card>
      )}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="In progress" value={active} tone="indigo" hint={`${d.counts.waiting_for_approval} awaiting approval`} />
        <Stat label="Completed" value={d.counts.completed} tone="green" />
        <Stat label="Failed" value={d.counts.failed} tone={d.counts.failed ? "red" : "slate"} />
        <Stat label="Pending approvals" value={d.pending_approvals} tone={d.pending_approvals ? "amber" : "slate"} />
      </div>
      {d.pending_approvals > 0 && can("approvals:read") && (
        <div className="mt-4"><Alert tone="amber" title="Human review needed"><Link className="underline" to="/approvals">{d.pending_approvals} request(s) are paused waiting for a decision.</Link></Alert></div>
      )}
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between"><h2 className="text-sm font-semibold text-slate-900">Runs, last 7 days</h2>
            <div className="flex gap-3 text-xs text-slate-500"><span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-emerald-500" />Completed</span><span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-red-400" />Failed</span><span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-slate-300" />Other</span></div></div>
          <RunsChart data={d.runs_by_day} />
        </Card>
        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Workspace</h2>
          <dl className="space-y-3 text-sm">
            <div className="flex items-center justify-between"><dt className="flex items-center gap-2 text-slate-500"><Bot className="h-4 w-4" aria-hidden />Agents</dt><dd className="font-semibold">{d.agents}</dd></div>
            <div className="flex items-center justify-between"><dt className="flex items-center gap-2 text-slate-500"><GitBranch className="h-4 w-4" aria-hidden />Workflows</dt><dd className="font-semibold">{d.workflows}</dd></div>
          </dl>
        </Card>
      </div>
      {can("runs:read") && (
        <Card className="mt-6">
          <div className="flex items-center justify-between px-5 py-4"><h2 className="text-sm font-semibold text-slate-900">Recent runs</h2><Link to="/runs" className="text-sm text-indigo-600 hover:underline">View all</Link></div>
          {d.recent_runs.length === 0 ? <p className="px-5 pb-6 text-sm text-slate-500">No runs yet.</p> : (
            <Table><thead className="bg-slate-50"><tr><th className={th}>Workflow</th><th className={th}>Status</th><th className={th}>Started</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{d.recent_runs.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50"><td className={td}><Link to={`/runs/${r.id}`} className="font-medium text-indigo-600 hover:underline">{r.workflow_name}</Link> <span className="text-xs text-slate-400">v{r.workflow_version}</span> {r.uses_mock && <MockBadge />}</td><td className={td}><StatusBadge status={r.status} /></td><td className={td}>{timeAgo(r.created_at)}</td></tr>
              ))}</tbody></Table>
          )}
        </Card>
      )}
    </>
  );
}
