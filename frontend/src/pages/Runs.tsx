import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, EmptyState, ErrorState, MockBadge, PageHeader, Pager, Select, Spinner, StatusBadge, Table, td, th } from "../components/ui";
import { duration, fmtDate } from "../lib/format";
import { get } from "../lib/api";
import { useWs } from "../lib/hooks";
import type { Page, Run } from "../lib/types";

const STATUSES = ["pending", "queued", "running", "waiting_for_approval", "completed", "failed", "rejected", "cancelled"];
const LIMIT = 25;

export default function Runs() {
  const ws = useWs();
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const q = useQuery({
    queryKey: [ws, "runs", status, offset],
    queryFn: () => get<Page<Run>>(`/workflow-runs?limit=${LIMIT}&offset=${offset}${status ? `&status=${status}` : ""}`),
    refetchInterval: 5000, placeholderData: (p) => p,
  });
  return (
    <>
      <PageHeader title="Run history" description="Every workflow execution, with its status and logs."
        actions={<Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
          <option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replaceAll("_", " ")}</option>)}</Select>} />
      <Card>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.data!.items.length === 0 ? (
          <EmptyState title="No runs found" description={status ? "No runs match this filter." : "Start a workflow from the Workflows page."} />
        ) : (
          <>
            <Table>
              <thead className="bg-slate-50"><tr><th className={th}>Workflow</th><th className={th}>Status</th><th className={th}>Trigger</th><th className={th}>Started</th><th className={th}>Duration</th><th className={th}>Steps</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{q.data!.items.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className={td}><Link className="font-medium text-indigo-600 hover:underline" to={`/runs/${r.id}`}>{r.workflow_name ?? "Workflow"}</Link> <span className="text-xs text-slate-400">v{r.workflow_version}</span> {r.uses_mock && <MockBadge />}</td>
                  <td className={td}><StatusBadge status={r.status} /></td>
                  <td className={td}><Badge>{r.trigger}</Badge> <span className="text-xs text-slate-500">{r.triggered_by_name}</span></td>
                  <td className={td}>{fmtDate(r.started_at ?? r.created_at)}</td><td className={td}>{duration(r.started_at, r.finished_at)}</td><td className={td}>{r.step_count}</td>
                </tr>))}</tbody>
            </Table>
            <Pager total={q.data!.total} limit={LIMIT} offset={offset} onChange={setOffset} />
          </>
        )}
      </Card>
    </>
  );
}
