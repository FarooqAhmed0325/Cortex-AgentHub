import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { cleanInputs, InputFields, type InputValues } from "../components/InputFields";
import { Alert, Button, Card, ConfirmDialog, EmptyState, ErrorState, Field, Input, Modal, PageHeader, Select, Spinner, Table, td, th, Toggle, useToast } from "../components/ui";
import { del, errorMessage, get, patch, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Schedule, WorkflowDetail, WorkflowSummary } from "../lib/types";

const PRESETS = [
  { label: "Every 15 minutes", cron: "*/15 * * * *" }, { label: "Hourly", cron: "0 * * * *" },
  { label: "Daily at 09:00", cron: "0 9 * * *" }, { label: "Weekdays at 09:00", cron: "0 9 * * 1-5" }, { label: "Mondays at 08:00", cron: "0 8 * * 1" },
];

function ScheduleForm({ onClose }: { onClose: () => void }) {
  const ws = useWs();
  const qc = useQueryClient();
  const toast = useToast();
  const workflows = useQuery({ queryKey: [ws, "workflows"], queryFn: () => get<WorkflowSummary[]>("/workflows") });
  const [workflowId, setWorkflowId] = useState("");
  const [name, setName] = useState("");
  const [cron, setCron] = useState("0 9 * * 1-5");
  const [tz, setTz] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const [values, setValues] = useState<InputValues>({});
  const [error, setError] = useState<string | null>(null);
  const detail = useQuery({ queryKey: [ws, "workflow", workflowId], queryFn: () => get<WorkflowDetail>(`/workflows/${workflowId}`), enabled: !!workflowId });
  const create = useMutation({
    mutationFn: () => post<Schedule>("/schedules", { workflow_id: workflowId, name, cron, timezone: tz, input: cleanInputs(values) }),
    onSuccess: () => { toast.success("Schedule created"); void qc.invalidateQueries({ queryKey: [ws, "schedules"] }); onClose(); },
    onError: (e) => setError(errorMessage(e)),
  });
  const publishable = (workflows.data ?? []).filter((w) => w.latest_published_version);
  const submit = (e: FormEvent) => { e.preventDefault(); setError(null); create.mutate(); };
  return (
    <Modal open onClose={onClose} title="New schedule" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="sched-form" loading={create.isPending}>Create schedule</Button></>}>
      <form id="sched-form" onSubmit={submit} className="space-y-4">
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Workflow" hint="Scheduled runs always use the latest published version.">{(i) => (
          <Select id={i} required value={workflowId} onChange={(e) => { setWorkflowId(e.target.value); setValues({}); }}>
            <option value="" disabled>Select a published workflow</option>{publishable.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </Select>)}</Field>
        <Field label="Schedule name">{(i) => <Input id={i} required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="Frequency" hint="Standard 5-field cron: minute hour day-of-month month day-of-week.">{(i) => (
          <div className="space-y-2">
            <Select aria-label="Cron preset" value={PRESETS.some((p) => p.cron === cron) ? cron : ""} onChange={(e) => e.target.value && setCron(e.target.value)}><option value="">Custom…</option>{PRESETS.map((p) => <option key={p.cron} value={p.cron}>{p.label}</option>)}</Select>
            <Input id={i} required className="font-mono" value={cron} onChange={(e) => setCron(e.target.value)} />
          </div>)}</Field>
        <Field label="Time zone" hint="IANA name, e.g. Asia/Karachi or UTC.">{(i) => <Input id={i} required value={tz} onChange={(e) => setTz(e.target.value)} />}</Field>
        {detail.data?.published && detail.data.published.input_schema.length > 0 && <div><h3 className="mb-2 text-sm font-medium text-slate-700">Inputs for each run</h3><InputFields schema={detail.data.published.input_schema} values={values} onChange={setValues} /></div>}
      </form>
    </Modal>
  );
}

export default function Schedules() {
  const ws = useWs();
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const canWrite = can("schedules:write");
  const [creating, setCreating] = useState(false);
  const [toDelete, setToDelete] = useState<Schedule | null>(null);
  const q = useQuery({ queryKey: [ws, "schedules"], queryFn: () => get<Schedule[]>("/schedules"), refetchInterval: 15000 });
  const refresh = () => qc.invalidateQueries({ queryKey: [ws, "schedules"] });
  const toggle = useMutation({ mutationFn: (s: Schedule) => patch<Schedule>(`/schedules/${s.id}`, { is_active: !s.is_active }), onSuccess: () => { void refresh(); }, onError: toast.error });
  const remove = useMutation({ mutationFn: (s: Schedule) => del(`/schedules/${s.id}`), onSuccess: () => { toast.success("Schedule deleted"); setToDelete(null); void refresh(); }, onError: toast.error });

  return (
    <>
      <PageHeader title="Schedules" description="Run published workflows automatically. Each time slot creates at most one run, even if the scheduler restarts."
        actions={canWrite && <Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden />New schedule</Button>} />
      <Card>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.data!.length === 0 ? (
          <EmptyState title="No schedules" description="Create a schedule to run a workflow on a recurring basis." action={canWrite ? <Button onClick={() => setCreating(true)}><CalendarClock className="h-4 w-4" aria-hidden />Create schedule</Button> : undefined} />
        ) : (
          <Table>
            <thead className="bg-slate-50"><tr><th className={th}>Name</th><th className={th}>Workflow</th><th className={th}>Cron / zone</th><th className={th}>Next run</th><th className={th}>Last run</th><th className={th}>Active</th><th className={th}><span className="sr-only">Actions</span></th></tr></thead>
            <tbody className="divide-y divide-slate-100">{q.data!.map((s) => (
              <tr key={s.id} className="hover:bg-slate-50">
                <td className={td + " font-medium"}>{s.name}</td>
                <td className={td}><Link className="text-indigo-600 hover:underline" to={`/workflows/${s.workflow_id}`}>{s.workflow_name}</Link></td>
                <td className={td}><code className="text-xs">{s.cron}</code><p className="text-xs text-slate-500">{s.timezone}</p></td>
                <td className={td}>{s.is_active ? fmtDate(s.next_run_at) : "-"}</td><td className={td}>{fmtDate(s.last_run_at)}</td>
                <td className={td}><Toggle label={`${s.is_active ? "Pause" : "Resume"} ${s.name}`} checked={s.is_active} disabled={!canWrite} onChange={() => toggle.mutate(s)} /></td>
                <td className={td + " text-right"}>{canWrite && <Button size="sm" variant="ghost" onClick={() => setToDelete(s)}>Delete</Button>}</td>
              </tr>))}</tbody>
          </Table>
        )}
      </Card>
      {creating && <ScheduleForm onClose={() => setCreating(false)} />}
      <ConfirmDialog open={!!toDelete} danger title="Delete schedule" confirmLabel="Delete" loading={remove.isPending} onClose={() => setToDelete(null)} onConfirm={() => toDelete && remove.mutate(toDelete)} message={<>Delete schedule <strong>{toDelete?.name}</strong>? Runs it already created are kept.</>} />
    </>
  );
}
