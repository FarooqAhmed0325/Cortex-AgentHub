import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, Bot, CheckSquare, Pencil, Play } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { RunDialog } from "../components/RunDialog";
import { Badge, Button, Card, ConfirmDialog, ErrorState, MockBadge, PageHeader, Spinner, StatusBadge, Table, td, th, useToast } from "../components/ui";
import { del, get } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate, timeAgo } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Agent, Page, Run, WorkflowDetail as WD, WorkflowDefinition } from "../lib/types";

function Flow({ def, agents }: { def: WorkflowDefinition; agents: Map<string, Agent> }) {
  return (
    <ol className="space-y-1">
      {def.steps.map((s, i) => {
        const rejected = def.edges.find((e) => e.source === s.id && e.condition === "rejected");
        const agent = s.agent_id ? agents.get(s.agent_id) : undefined;
        return (
          <li key={s.id}>
            <div className="flex items-start gap-3 rounded-lg p-3 ring-1 ring-inset ring-slate-200">
              <div className={`rounded-lg p-2 ${s.type === "agent" ? "bg-indigo-50 text-indigo-600" : "bg-amber-50 text-amber-600"}`}>{s.type === "agent" ? <Bot className="h-4 w-4" aria-hidden /> : <CheckSquare className="h-4 w-4" aria-hidden />}</div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-slate-900">{i + 1}. {s.name} <code className="ml-1 text-xs font-normal text-slate-400">{s.id}</code></p>
                {s.type === "agent" ? <p className="text-xs text-slate-500">Agent: {agent?.name ?? "unknown"}{s.agent_version ? ` (pinned v${s.agent_version})` : ""} · up to {s.retry?.max_attempts ?? 1} attempt(s)</p>
                  : <p className="text-xs text-slate-500">Human approval · {rejected ? `if rejected, go back to “${def.steps.find((x) => x.id === rejected.target)?.name}”` : "if rejected, the run ends as Rejected"}</p>}
                {s.prompt && <p className="mt-1 line-clamp-2 whitespace-pre-wrap text-xs text-slate-500">{s.prompt}</p>}
              </div>
            </div>
            {i < def.steps.length - 1 && <div className="flex justify-center py-0.5 text-slate-300"><ArrowDown className="h-4 w-4" aria-hidden /></div>}
          </li>
        );
      })}
    </ol>
  );
}

export default function WorkflowDetail() {
  const { id } = useParams();
  const ws = useWs();
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [running, setRunning] = useState(false);
  const [archiving, setArchiving] = useState(false);
  const q = useQuery({ queryKey: [ws, "workflow", id], queryFn: () => get<WD>(`/workflows/${id}`) });
  const agents = useQuery({ queryKey: [ws, "agents"], queryFn: () => get<Agent[]>("/agents") });
  const runs = useQuery({ queryKey: [ws, "wf-runs", id], queryFn: () => get<Page<Run>>(`/workflow-runs?workflow_id=${id}&limit=8`), enabled: can("runs:read"), refetchInterval: 4000 });
  const archive = useMutation({
    mutationFn: () => del(`/workflows/${id}`),
    onSuccess: () => { toast.success("Workflow archived"); void qc.invalidateQueries({ queryKey: [ws, "workflows"] }); nav("/workflows"); }, onError: toast.error,
  });
  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const w = q.data!;
  const agentMap = new Map((agents.data ?? []).map((a) => [a.id, a]));
  const shown = w.published ?? w.draft;

  return (
    <>
      <PageHeader title={w.name} description={w.description || undefined}
        actions={<>
          {can("workflows:trigger") && <Button disabled={!w.published} onClick={() => setRunning(true)}><Play className="h-4 w-4" aria-hidden />Run</Button>}
          {can("workflows:write") && <Link to={`/workflows/${w.id}/edit`}><Button variant="secondary"><Pencil className="h-4 w-4" aria-hidden />Edit</Button></Link>}
          {can("workflows:write") && <Button variant="ghost" onClick={() => setArchiving(true)}>Archive</Button>}
        </>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <div className="mb-4 flex items-center gap-2"><h2 className="text-sm font-semibold text-slate-900">{w.published ? `Published definition (v${w.latest_published_version})` : "Draft definition"}</h2>{!w.published && <Badge tone="amber">Not published</Badge>}{w.has_draft && w.published && <Badge tone="blue">Has unpublished draft</Badge>}</div>
          {shown && shown.steps.length ? <Flow def={shown} agents={agentMap} /> : <p className="text-sm text-slate-500">No steps yet. Open the builder to add some.</p>}
          {shown && shown.input_schema.length > 0 && <div className="mt-5"><h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Inputs</h3><div className="flex flex-wrap gap-2">{shown.input_schema.map((f) => <Badge key={f.name}>{f.name}: {f.type}{f.required ? "" : "?"}</Badge>)}</div></div>}
        </Card>
        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Versions</h2>
          <ul className="space-y-2 text-sm">{w.versions.map((v) => <li key={v.id} className="flex items-center justify-between"><span>v{v.version}</span><span className="flex items-center gap-2"><StatusBadge status={v.status} /><span className="text-xs text-slate-400">{fmtDate(v.published_at ?? v.created_at)}</span></span></li>)}</ul>
          <p className="mt-3 text-xs text-slate-500">Published versions are immutable. Runs always reference the exact version they started with.</p>
        </Card>
      </div>
      {can("runs:read") && (
        <Card className="mt-6">
          <div className="flex items-center justify-between px-5 py-4"><h2 className="text-sm font-semibold text-slate-900">Recent runs</h2><Link to="/runs" className="text-sm text-indigo-600 hover:underline">All runs</Link></div>
          {runs.data && runs.data.items.length > 0 ? (
            <Table><thead className="bg-slate-50"><tr><th className={th}>Run</th><th className={th}>Status</th><th className={th}>Version</th><th className={th}>Started</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{runs.data.items.map((r) => <tr key={r.id} className="hover:bg-slate-50"><td className={td}><Link className="font-medium text-indigo-600 hover:underline" to={`/runs/${r.id}`}>{r.id.slice(0, 8)}</Link> {r.uses_mock && <MockBadge />}</td><td className={td}><StatusBadge status={r.status} /></td><td className={td}>v{r.workflow_version}</td><td className={td}>{timeAgo(r.created_at)}</td></tr>)}</tbody></Table>
          ) : <p className="px-5 pb-6 text-sm text-slate-500">No runs yet.</p>}
        </Card>
      )}
      {running && <RunDialog workflowId={w.id} workflowName={w.name} schema={w.published?.input_schema ?? []} onClose={() => setRunning(false)} />}
      <ConfirmDialog open={archiving} danger title="Archive workflow" confirmLabel="Archive" loading={archive.isPending} onClose={() => setArchiving(false)} onConfirm={() => archive.mutate()} message={<>Archive <strong>{w.name}</strong>? Its schedules will be deactivated. Run history is kept.</>} />
    </>
  );
}
