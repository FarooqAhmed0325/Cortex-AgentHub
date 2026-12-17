import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Alert, Button, Card, EmptyState, ErrorState, MockBadge, PageHeader, Spinner, Stat, StatusBadge, Table, td, th, useToast } from "../components/ui";
import { get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { duration, timeAgo } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Queue, Run } from "../lib/types";

export default function TaskQueue() {
  const ws = useWs();
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const q = useQuery({ queryKey: [ws, "queue"], queryFn: () => get<Queue>("/task-queue"), refetchInterval: 3000 });
  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "cancel" | "retry" }) => post<Run>(`/workflow-runs/${id}/${action}`),
    onSuccess: () => { toast.success("Done"); void qc.invalidateQueries({ queryKey: [ws, "queue"] }); }, onError: toast.error,
  });
  if (q.isLoading) return <Spinner />;
  if (q.isError || !q.data) return <ErrorState error={q.error ?? new Error("Unavailable")} retry={() => q.refetch()} />;
  const d = q.data;
  const c = (k: string) => d.counts[k] ?? 0;
  const manage = can("runs:manage");
  return (
    <>
      <PageHeader title="Task queue" description="Live view of run execution. Refreshes every few seconds." />
      {!d.broker_ok && <div className="mb-4"><Alert tone="red" title="Message broker unreachable">Redis cannot be reached, so new runs will not start until it is back. The reconciler re-queues stranded runs automatically.</Alert></div>}
      {d.broker_ok && d.workers.length === 0 && <div className="mb-4"><Alert title="No workers online">Runs will stay queued until a Celery worker is started.</Alert></div>}
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4 lg:grid-cols-6">
        <Stat label="Queued" value={c("pending") + c("queued")} tone="indigo" /><Stat label="Running" value={c("running")} tone="indigo" />
        <Stat label="Waiting approval" value={c("waiting_for_approval")} tone="amber" /><Stat label="Failed" value={c("failed")} tone="red" />
        <Stat label="Broker depth" value={d.queue_depth ?? "n/a"} /><Stat label="Workers" value={d.workers.length} tone={d.workers.length ? "green" : "red"} hint={d.workers.join(", ") || undefined} />
      </div>
      <Card>
        <div className="border-b border-slate-100 px-4 py-3"><h2 className="text-sm font-semibold text-slate-900">Active and failed runs</h2></div>
        {d.items.length === 0 ? <EmptyState title="Queue is empty" description="No runs are active or failed." /> : (
          <Table>
            <thead className="bg-slate-50"><tr><th className={th}>Workflow</th><th className={th}>Status</th><th className={th}>Current step</th><th className={th}>Created</th><th className={th}>Duration</th><th className={th}><span className="sr-only">Actions</span></th></tr></thead>
            <tbody className="divide-y divide-slate-100">{d.items.map((r) => (
              <tr key={r.id}>
                <td className={td}><Link className="font-medium text-indigo-600 hover:underline" to={`/runs/${r.id}`}>{r.workflow_name}</Link> {r.uses_mock && <MockBadge />}</td>
                <td className={td}><StatusBadge status={r.status} /></td><td className={td}>{r.current_step_id ?? "-"}</td>
                <td className={td}>{timeAgo(r.created_at)}</td><td className={td}>{duration(r.started_at, r.finished_at)}</td>
                <td className={td + " text-right"}>{manage && (r.status === "failed"
                  ? <Button size="sm" variant="secondary" disabled={act.isPending} onClick={() => act.mutate({ id: r.id, action: "retry" })}>Retry</Button>
                  : <Button size="sm" variant="ghost" disabled={act.isPending} onClick={() => act.mutate({ id: r.id, action: "cancel" })}>Cancel</Button>)}</td>
              </tr>))}</tbody>
          </Table>)}
      </Card>
    </>
  );
}
