import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitBranch, Play, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { RunDialog } from "../components/RunDialog";
import { Alert, Badge, Button, Card, EmptyState, ErrorState, Field, Input, Modal, PageHeader, Spinner, Table, td, th, useToast } from "../components/ui";
import { errorMessage, get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { timeAgo } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { WorkflowDetail, WorkflowSummary } from "../lib/types";

function NewWorkflow({ onClose }: { onClose: () => void }) {
  const ws = useWs();
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () => post<WorkflowDetail>("/workflows", { name, description }),
    onSuccess: (w) => { toast.success("Workflow created"); void qc.invalidateQueries({ queryKey: [ws, "workflows"] }); nav(`/workflows/${w.id}/edit`); },
    onError: (e) => setError(errorMessage(e)),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); setError(null); create.mutate(); };
  return (
    <Modal open onClose={onClose} title="New workflow" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="wf-form" loading={create.isPending}>Create and open builder</Button></>}>
      <form id="wf-form" onSubmit={submit} className="space-y-4">
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Name">{(i) => <Input id={i} required maxLength={160} autoFocus value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="Description">{(i) => <Input id={i} maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} />}</Field>
      </form>
    </Modal>
  );
}

export default function Workflows() {
  const ws = useWs();
  const { can } = useAuth();
  const [creating, setCreating] = useState(false);
  const [running, setRunning] = useState<WorkflowSummary | null>(null);
  const [runSchema, setRunSchema] = useState<WorkflowDetail | null>(null);
  const toast = useToast();
  const q = useQuery({ queryKey: [ws, "workflows"], queryFn: () => get<WorkflowSummary[]>("/workflows") });
  const canWrite = can("workflows:write");

  const openRun = async (w: WorkflowSummary) => {
    try { setRunSchema(await get<WorkflowDetail>(`/workflows/${w.id}`)); setRunning(w); } catch (e) { toast.error(e); }
  };

  return (
    <>
      <PageHeader title="Workflows" description="Chain agents and human approval steps into reliable, versioned automations."
        actions={canWrite && <Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden />New workflow</Button>} />
      <Card>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.data!.length === 0 ? (
          <EmptyState title="No workflows yet" description="Create a workflow, add agent steps and publish it." action={canWrite ? <Button onClick={() => setCreating(true)}><GitBranch className="h-4 w-4" aria-hidden />Create workflow</Button> : undefined} />
        ) : (
          <Table>
            <thead className="bg-slate-50"><tr><th className={th}>Name</th><th className={th}>Status</th><th className={th}>Steps</th><th className={th}>Updated</th><th className={th}><span className="sr-only">Actions</span></th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {q.data!.map((w) => (
                <tr key={w.id} className="hover:bg-slate-50">
                  <td className={td}><Link to={`/workflows/${w.id}`} className="font-medium text-indigo-600 hover:underline">{w.name}</Link>{w.description && <p className="max-w-xs truncate text-xs text-slate-500">{w.description}</p>}</td>
                  <td className={td}><div className="flex flex-wrap gap-1">{w.latest_published_version ? <Badge tone="green">Published v{w.latest_published_version}</Badge> : <Badge tone="amber">Unpublished</Badge>}{w.has_draft && <Badge tone="blue">Unpublished changes</Badge>}</div></td>
                  <td className={td}>{w.step_count}</td>
                  <td className={td}>{timeAgo(w.updated_at)}</td>
                  <td className={td + " text-right"}><div className="flex justify-end gap-2">
                    {can("workflows:trigger") && <Button size="sm" disabled={!w.latest_published_version} title={w.latest_published_version ? "Run this workflow" : "Publish first"} onClick={() => void openRun(w)}><Play className="h-3.5 w-3.5" aria-hidden />Run</Button>}
                    {canWrite && <Link to={`/workflows/${w.id}/edit`}><Button size="sm" variant="secondary">Edit</Button></Link>}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {creating && <NewWorkflow onClose={() => setCreating(false)} />}
      {running && runSchema && <RunDialog workflowId={running.id} workflowName={running.name} schema={runSchema.published?.input_schema ?? []} onClose={() => { setRunning(null); setRunSchema(null); }} />}
    </>
  );
}
