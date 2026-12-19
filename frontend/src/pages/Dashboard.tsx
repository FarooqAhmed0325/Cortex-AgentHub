import { useQuery } from "@tanstack/react-query";
import { Bot, CheckCircle2, GitBranch, Play } from "lucide-react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, ErrorState, MockBadge, PageHeader, Spinner, StatusBadge, Table, td, th } from "../components/ui";
import { get } from "../lib/api";
import { useAuth } from "../lib/auth";
import { timeAgo } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Dashboard as DashboardData, RunStatus } from "../lib/types";

const RUN_STATUSES: RunStatus[] = ["pending", "queued", "running", "waiting_for_approval", "completed", "failed", "rejected", "cancelled"];

function RunsChart({ data }: { data: DashboardData["runs_by_day"] }) {
  const max = Math.max(1, ...data.map((day) => day.total));
  const hasRuns = data.some((day) => day.total > 0);
  const plotHeight = 120;
  const dayLabel = (date: string) => new Date(`${date}T00:00:00Z`).toLocaleDateString(undefined, { weekday: "short", timeZone: "UTC" });

  if (!hasRuns) {
    return <p className="flex h-32 items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">No runs in the last 7 days</p>;
  }

  return (
    <div className="relative">
      <div className="pointer-events-none absolute inset-x-0 top-0 flex flex-col justify-between" style={{ height: plotHeight }} aria-hidden="true">
        {[1, 0.66, 0.33, 0].map((fraction) => <div key={fraction} className="border-t border-dashed border-slate-200" />)}
      </div>
      <div className="relative grid grid-cols-7 gap-2" role="group" aria-label="Runs per day for the last 7 days">
        {data.map((day) => {
          const segments = [
            { label: "Other", count: day.other, color: "bg-slate-400" },
            { label: "Completed", count: day.completed, color: "bg-emerald-600" },
            { label: "Failed", count: day.failed, color: "bg-red-500" },
          ];
          const details = `${day.date}: ${day.total} total runs, ${day.completed} completed, ${day.failed} failed, ${day.other} other`;
          return (
            <div key={day.date} className="group flex min-w-0 flex-col items-center gap-2">
              <span className="h-4 text-xs tabular-nums text-slate-500">{day.total || ""}</span>
              <div
                className="flex w-full items-end justify-center focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-700"
                style={{ height: plotHeight }}
                title={details}
                aria-label={details}
                role="img"
                tabIndex={0}
              >
                <div className="flex h-full w-full max-w-12 flex-col-reverse justify-end overflow-hidden rounded-t-md">
                  {segments.map((segment) => {
                    if (!segment.count) return null;
                    const height = Math.max(3, (segment.count / max) * plotHeight);
                    return <div key={segment.label} className={`w-full shrink-0 ${segment.color}`} style={{ height: `${height}px` }} />;
                  })}
                </div>
              </div>
              <span className="text-[11px] text-slate-500">{dayLabel(day.date)}</span>
              <span className="sr-only">{details}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function Dashboard() {
  const ws = useWs();
  const { can } = useAuth();
  const q = useQuery({ queryKey: [ws, "dashboard"], queryFn: () => get<DashboardData>("/dashboard"), refetchInterval: 5000 });
  if (!q.data) return q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : <Spinner />;
  const d = q.data!;
  const failedCount = d.counts.failed ?? 0;
  const recentFailures = d.recent_runs.filter((run) => run.status === "failed").slice(0, 3);
  const updatedAt = new Date(q.dataUpdatedAt);
  const updatedAtLabel = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" }).format(updatedAt);
  const empty = d.agents === 0 || d.workflows === 0;

  return (
    <>
      <PageHeader title="Dashboard" description="Workflow activity across your workspace." actions={<>
        <p className="text-xs text-slate-500">
          {q.isError ? <span className="font-medium text-amber-800">Refresh failed; last successful update </span> : "Last updated "}
          <time dateTime={updatedAt.toISOString()}>{updatedAtLabel}</time>
        </p>
        {can("workflows:read") && <Link to="/workflows"><Button><Play className="h-4 w-4" aria-hidden />Run a workflow</Button></Link>}
      </>} />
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
      <Card className="p-4 sm:p-5">
        <h2 className="mb-4 text-sm font-semibold text-slate-900">Workflow run statuses</h2>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-4">
          {RUN_STATUSES.map((status) => (
            <div key={status} className="min-w-0 border-b border-slate-100 pb-3 last:border-0 sm:border-0 sm:pb-0">
              <dt><StatusBadge status={status} /></dt>
              <dd className="mt-2 text-xl font-semibold tabular-nums text-slate-900">{d.counts[status] ?? 0}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-4 flex items-center justify-between border-t border-slate-200 pt-3 text-sm">
          <span className="font-medium text-slate-700">Pending approval requests</span>
          <span className="tabular-nums text-slate-900">{d.pending_approvals}</span>
        </div>
      </Card>
      {d.pending_approvals > 0 && can("approvals:read") && (
        <div className="mt-4"><Alert tone="amber" title="Human review needed"><Link className="underline" to="/approvals">{d.pending_approvals} request(s) are paused waiting for a decision.</Link></Alert></div>
      )}
      {can("runs:read") && failedCount > 0 && (
        <Card className="mt-4 p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recent failed runs</h2>
              <p className="mt-1 text-xs text-slate-500">{failedCount} failed run(s) in this workspace</p>
            </div>
            <Link to="/runs" className="text-sm font-medium text-[#183b56] hover:underline">View run history</Link>
          </div>
          {recentFailures.length ? (
            <ul className="mt-3 divide-y divide-slate-100">
              {recentFailures.map((run) => (
                <li key={run.id} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                        <Link to={`/runs/${run.id}`} className="font-medium text-[#183b56] hover:underline">{run.workflow_name ?? "Workflow"}</Link>
                        {run.workflow_version != null && <span className="text-xs text-slate-400">v{run.workflow_version}</span>}
                        <span className="text-xs text-slate-500">{timeAgo(run.finished_at ?? run.created_at)}</span>
                      </div>
                      <p className="mt-1 line-clamp-2 break-words text-sm text-red-800" title={run.error ?? undefined}>{run.error ?? "No run error summary is available."}</p>
                    </div>
                    <Link to={`/runs/${run.id}`} className="shrink-0 text-sm font-medium text-[#183b56] hover:underline">Inspect run</Link>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-slate-600">No failed runs appear in the 8 most recent runs. Use run history to find older failures.</p>
          )}
        </Card>
      )}
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between"><h2 className="text-sm font-semibold text-slate-900">Runs, last 7 days</h2>
            <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500"><span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-emerald-600" />Completed</span><span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-red-500" />Failed</span><span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-slate-400" />Other</span></div></div>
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
