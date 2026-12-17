import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, RotateCcw } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApprovalDecision } from "./Approvals";
import { Alert, Badge, Button, Card, ConfirmDialog, ErrorState, MockBadge, PageHeader, Spinner, Stat, StatusBadge, useToast } from "../components/ui";
import { errorMessage, get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { duration, fmtDate, isActive } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Attempt, Run, RunDetail as RunDetailT, RunEvent, StepExecution } from "../lib/types";

const pre = "max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 font-mono text-xs text-slate-700";
const text = (o: Record<string, unknown> | null): string => (o ? (typeof o.text === "string" ? o.text : JSON.stringify(o, null, 2)) : "");

function AttemptView({ a }: { a: Attempt }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <button className="flex w-full items-center gap-2 text-left text-sm" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? <ChevronDown className="h-4 w-4" aria-hidden /> : <ChevronRight className="h-4 w-4" aria-hidden />}
        <span className="font-medium">Attempt {a.attempt_no}</span><StatusBadge status={a.status} />
        <span className="text-xs text-slate-500">{a.is_mock ? <MockBadge /> : `${a.provider} · ${a.model}`}</span>
        <span className="ml-auto text-xs text-slate-400">{a.prompt_tokens + a.completion_tokens} tokens</span>
      </button>
      {open && (
        <div className="mt-3 space-y-2">
          {a.error && <Alert tone="red">{a.error}</Alert>}
          {(a.trace ?? []).map((t, i) => (
            <div key={i} className="text-xs">
              {t.type === "llm" ? (<><p className="mb-1 font-semibold text-indigo-700">Model response {t.iteration !== undefined ? `#${t.iteration + 1}` : ""}{t.tool_calls?.length ? ` → calls ${t.tool_calls.join(", ")}` : ""}</p>{t.content && <pre className={pre}>{t.content}</pre>}</>)
                : (<><p className={`mb-1 font-semibold ${t.denied ? "text-red-700" : "text-emerald-700"}`}>Tool {t.name} {t.denied ? "(denied)" : t.ok ? "ok" : "failed"}{t.duration_ms !== undefined ? ` · ${t.duration_ms} ms` : ""}</p>
                  <pre className={pre}>{`args: ${t.arguments ?? ""}\n→ ${t.result ?? ""}`}</pre></>)}
            </div>
          ))}
          {(!a.trace || a.trace.length === 0) && !a.error && <p className="text-xs text-slate-500">No trace recorded.</p>}
        </div>
      )}
    </div>
  );
}

function StepView({ s }: { s: StepExecution }) {
  const [open, setOpen] = useState(s.status === "failed" || s.status === "running");
  return (
    <Card className="p-4">
      <button className="flex w-full items-center gap-2 text-left" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? <ChevronDown className="h-4 w-4" aria-hidden /> : <ChevronRight className="h-4 w-4" aria-hidden />}
        <span className="font-medium text-slate-900">{s.step_name}</span>
        {s.iteration > 1 && <Badge tone="violet">pass {s.iteration}</Badge>}
        <Badge>{s.step_type === "agent" ? "agent" : "approval"}</Badge><StatusBadge status={s.status} />
        <span className="ml-auto text-xs text-slate-500">{duration(s.started_at, s.finished_at)}</span>
      </button>
      {open && (
        <div className="mt-3 space-y-3">
          {s.error && <Alert tone="red" title="Step error">{s.error}</Alert>}
          {s.input && <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Input</p><pre className={pre}>{text(s.input)}</pre></div>}
          {s.output && <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Output</p><pre className={pre}>{text(s.output)}</pre></div>}
          {s.attempts.map((a) => <AttemptView key={a.id} a={a} />)}
        </div>
      )}
    </Card>
  );
}

export default function RunDetail() {
  const { id } = useParams();
  const ws = useWs();
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [confirmCancel, setConfirmCancel] = useState(false);
  const q = useQuery({
    queryKey: [ws, "run", id], queryFn: () => get<RunDetailT>(`/workflow-runs/${id}`),
    refetchInterval: (query) => (query.state.data && !isActive(query.state.data.status) ? false : 2000),
  });
  const active = q.data ? isActive(q.data.status) : true;
  const events = useQuery({
    queryKey: [ws, "run-events", id], queryFn: () => get<RunEvent[]>(`/workflow-runs/${id}/events?limit=500`),
    refetchInterval: active ? 2000 : false,
  });
  const refresh = () => { void qc.invalidateQueries({ queryKey: [ws, "run", id] }); void qc.invalidateQueries({ queryKey: [ws, "run-events", id] }); };
  const cancel = useMutation({ mutationFn: () => post<Run>(`/workflow-runs/${id}/cancel`), onSuccess: () => { toast.success("Cancellation requested"); setConfirmCancel(false); refresh(); }, onError: toast.error });
  const retry = useMutation({ mutationFn: () => post<Run>(`/workflow-runs/${id}/retry`), onSuccess: () => { toast.success("Run re-queued"); refresh(); }, onError: toast.error });

  if (q.isLoading) return <Spinner />;
  if (q.isError || !q.data) return <ErrorState error={q.error ?? new Error("Not found")} retry={() => q.refetch()} />;
  const r = q.data;
  const pending = r.approvals.filter((a) => a.status === "pending");
  const canManage = can("runs:manage");
  return (
    <>
      <PageHeader title={r.workflow_name ?? "Run"} description={`Run ${r.id.slice(0, 8)} · workflow v${r.workflow_version}`}
        actions={<>
          <Link to="/runs"><Button variant="secondary">All runs</Button></Link>
          {canManage && active && <Button variant="danger" onClick={() => setConfirmCancel(true)}>Cancel run</Button>}
          {canManage && r.status === "failed" && <Button loading={retry.isPending} onClick={() => retry.mutate()}><RotateCcw className="h-4 w-4" aria-hidden />Retry from failed step</Button>}
        </>} />
      {r.uses_mock && <div className="mb-4"><Alert tone="violet" title="Mock provider">This run used the Mock provider. Its output is simulated and was not produced by a real LLM.</Alert></div>}
      {r.error && <div className="mb-4"><Alert tone="red" title="Run error">{r.error}</Alert></div>}
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Status" value={<StatusBadge status={r.status} />} />
        <Stat label="Duration" value={duration(r.started_at, r.finished_at)} hint={`Started ${fmtDate(r.started_at)}`} />
        <Stat label="Steps executed" value={r.step_count} />
        <Stat label="Triggered by" value={<span className="text-base">{r.triggered_by_name ?? r.trigger}</span>} hint={r.trigger} />
      </div>
      {pending.map((a) => <div key={a.id} className="mb-4"><ApprovalDecision approval={a} /></div>)}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          <h2 className="text-sm font-semibold text-slate-900">Steps</h2>
          {r.steps.length === 0 && <Card className="p-6 text-sm text-slate-500">{active ? "Waiting for a worker to pick this run up…" : "No steps were executed."}</Card>}
          {r.steps.map((s) => <StepView key={s.id} s={s} />)}
          {r.output?.text && <Card className="p-4"><h3 className="mb-2 text-sm font-semibold text-slate-900">Final output</h3><pre className={pre}>{r.output.text}</pre></Card>}
        </div>
        <div className="space-y-4">
          <Card className="p-4"><h2 className="mb-2 text-sm font-semibold text-slate-900">Run input</h2><pre className={pre}>{Object.keys(r.input).length ? JSON.stringify(r.input, null, 2) : "(none)"}</pre></Card>
          <Card className="p-4">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">Event log</h2>
            {events.isError ? <p className="text-xs text-red-600">{errorMessage(events.error)}</p> : (
              <ol className="max-h-96 space-y-2 overflow-auto text-xs">
                {(events.data ?? []).map((e) => (<li key={e.id}><span className="text-slate-400">{new Date(e.created_at).toLocaleTimeString()}</span> <span className="font-medium text-slate-600">{e.type}</span><p className="text-slate-700">{e.message}</p></li>))}
                {events.data?.length === 0 && <li className="text-slate-500">No events yet.</li>}
              </ol>)}
          </Card>
        </div>
      </div>
      <ConfirmDialog open={confirmCancel} danger title="Cancel run" confirmLabel="Cancel run" loading={cancel.isPending} onClose={() => setConfirmCancel(false)} onConfirm={() => cancel.mutate()} message="The run stops at the next safe point. Completed steps are kept." />
    </>
  );
}
