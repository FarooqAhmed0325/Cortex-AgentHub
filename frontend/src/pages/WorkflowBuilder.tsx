import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Bot, CheckCircle2, CheckSquare, Plus, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Badge, Button, Card, ErrorState, Field, Input, PageHeader, Select, Spinner, Textarea, useToast } from "../components/ui";
import { errorMessage, get, post, put } from "../lib/api";
import { useAuth } from "../lib/auth";
import { slugify } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Agent, DefEdge, DefStep, InputField, WorkflowDefinition, WorkflowDetail } from "../lib/types";

interface BStep {
  id: string; name: string; type: "agent" | "approval"; agent_id: string; prompt: string; max_attempts: number;
  backoff: number; instructions: string; content_template: string; rejectTo: string; // "" = end the run as rejected
}
interface Model { steps: BStep[]; inputs: InputField[]; timeout: string }

function fromDefinition(def: WorkflowDefinition | null): Model {
  if (!def) return { steps: [], inputs: [], timeout: "" };
  return {
    inputs: def.input_schema ?? [],
    timeout: def.limits?.timeout_seconds ? String(def.limits.timeout_seconds) : "",
    steps: (def.steps ?? []).map((s) => ({
      id: s.id, name: s.name, type: s.type, agent_id: s.agent_id ?? "", prompt: s.prompt ?? "",
      max_attempts: s.retry?.max_attempts ?? 2, backoff: s.retry?.backoff_seconds ?? 2,
      instructions: s.instructions ?? "", content_template: s.content_template ?? "",
      rejectTo: (def.edges ?? []).find((e) => e.source === s.id && e.condition === "rejected")?.target ?? "",
    })),
  };
}

/** The builder edits an ordered list; edges are derived: each step flows to the next, rejections may loop back. */
function toDefinition(m: Model): WorkflowDefinition {
  const steps: DefStep[] = m.steps.map((s) => s.type === "agent"
    ? { id: s.id, name: s.name, type: "agent", agent_id: s.agent_id || null, prompt: s.prompt, retry: { max_attempts: s.max_attempts, backoff_seconds: s.backoff } }
    : { id: s.id, name: s.name, type: "approval", instructions: s.instructions, content_template: s.content_template });
  const edges: DefEdge[] = [];
  m.steps.forEach((s, i) => {
    const next = m.steps[i + 1];
    if (next) edges.push({ source: s.id, target: next.id, condition: s.type === "agent" ? "always" : "approved" });
    if (s.type === "approval" && s.rejectTo) edges.push({ source: s.id, target: s.rejectTo, condition: "rejected" });
  });
  return { input_schema: m.inputs, steps, edges, start: m.steps[0]?.id ?? "", limits: { timeout_seconds: m.timeout ? Number(m.timeout) : null } };
}

function uniqueId(base: string, taken: Set<string>): string {
  let id = base || "step";
  for (let n = 2; taken.has(id); n++) id = `${base}_${n}`;
  return id;
}

export default function WorkflowBuilder() {
  const { id } = useParams();
  const ws = useWs();
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [model, setModel] = useState<Model>({ steps: [], inputs: [], timeout: "" });
  const [loaded, setLoaded] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);
  const [saveError, setSaveError] = useState<string | null>(null);
  const focusRef = useRef<{ stepId: string; field: "prompt" | "content_template" } | null>(null);

  const wf = useQuery({ queryKey: [ws, "workflow", id], queryFn: () => get<WorkflowDetail>(`/workflows/${id}`) });
  const agents = useQuery({ queryKey: [ws, "agents", "active"], queryFn: () => get<Agent[]>("/agents?active_only=true") });

  useEffect(() => {
    if (wf.data && !loaded) {
      setName(wf.data.name); setDescription(wf.data.description);
      setModel(fromDefinition(wf.data.draft ?? wf.data.published));
      setLoaded(true);
    }
  }, [wf.data, loaded]);

  const definition = useMemo(() => toDefinition(model), [model]);
  const update = (fn: (m: Model) => Model) => { setModel(fn); setDirty(true); };
  const patchStep = (sid: string, p: Partial<BStep>) => update((m) => ({ ...m, steps: m.steps.map((s) => (s.id === sid ? { ...s, ...p } : s)) }));

  // Live validation by the server (the same rules that gate publishing).
  useEffect(() => {
    if (!loaded) return;
    if (model.steps.length === 0) { setProblems(["Add at least one step."]); return; }
    const t = setTimeout(async () => {
      try { setProblems((await post<{ errors: string[] }>("/workflows/validate", { definition })).errors); } catch { /* ignore transient errors */ }
    }, 500);
    return () => clearTimeout(t);
  }, [definition, loaded, model.steps.length]);

  const addStep = (type: "agent" | "approval") => update((m) => {
    const taken = new Set(m.steps.map((s) => s.id));
    const label = type === "agent" ? "Agent step" : "Human approval";
    const sid = uniqueId(slugify(`${type === "agent" ? "step" : "review"}_${m.steps.length + 1}`), taken);
    return { ...m, steps: [...m.steps, { id: sid, name: label, type, agent_id: type === "agent" ? agents.data?.[0]?.id ?? "" : "", prompt: "", max_attempts: 2, backoff: 2, instructions: type === "approval" ? "Review the output below and approve or reject it." : "", content_template: "", rejectTo: "" }] };
  });
  const move = (i: number, dir: -1 | 1) => update((m) => {
    const j = i + dir;
    if (j < 0 || j >= m.steps.length) return m;
    const steps = [...m.steps];
    [steps[i], steps[j]] = [steps[j], steps[i]];
    return { ...m, steps };
  });
  const remove = (sid: string) => update((m) => ({ ...m, steps: m.steps.filter((s) => s.id !== sid).map((s) => (s.rejectTo === sid ? { ...s, rejectTo: "" } : s)) }));
  const insertVar = (sid: string, field: "prompt" | "content_template", token: string) => patchStep(sid, { [field]: ((model.steps.find((s) => s.id === sid)?.[field]) ?? "") + token } as Partial<BStep>);

  const refresh = () => { void qc.invalidateQueries({ queryKey: [ws, "workflow", id] }); void qc.invalidateQueries({ queryKey: [ws, "workflows"] }); };
  const saveDraft = useMutation({
    mutationFn: () => put<WorkflowDetail>(`/workflows/${id}/draft`, { name, description, definition }),
    onSuccess: () => { setDirty(false); setSaveError(null); toast.success("Draft saved"); refresh(); }, onError: (e) => setSaveError(errorMessage(e)),
  });
  const publish = useMutation({
    mutationFn: async () => { await put<WorkflowDetail>(`/workflows/${id}/draft`, { name, description, definition }); return post<WorkflowDetail>(`/workflows/${id}/publish`); },
    onSuccess: (w) => { setDirty(false); setSaveError(null); toast.success(`Published v${w.latest_published_version}`); refresh(); nav(`/workflows/${id}`); },
    onError: (e) => setSaveError(errorMessage(e)),
  });

  if (wf.isLoading || !loaded) return wf.isError ? <ErrorState error={wf.error} retry={() => wf.refetch()} /> : <Spinner />;
  if (!can("workflows:write")) return <Alert tone="red">You do not have permission to edit workflows.</Alert>;
  const agentOptions = agents.data ?? [];
  const varChips = (idx: number) => [...model.inputs.map((f) => `{{input.${f.name}}}`), "{{last_output}}", "{{feedback}}", ...model.steps.slice(0, idx).map((s) => `{{steps.${s.id}.output}}`)];

  return (
    <>
      <PageHeader title="Workflow builder" description="Steps run top to bottom. Each agent step receives the workflow inputs and earlier outputs through {{variables}}."
        actions={<>{dirty && <Badge tone="amber">Unsaved changes</Badge>}<Link to={`/workflows/${id}`}><Button variant="secondary">Close</Button></Link>
          <Button variant="secondary" loading={saveDraft.isPending} disabled={!dirty} onClick={() => saveDraft.mutate()}>Save draft</Button>
          <Button loading={publish.isPending} disabled={problems.length > 0} onClick={() => publish.mutate()}>Save & publish</Button></>} />
      {saveError && <div className="mb-4"><Alert tone="red" title="Could not save">{saveError}</Alert></div>}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card className="space-y-4 p-5">
            <Field label="Workflow name">{(i) => <Input id={i} maxLength={160} value={name} onChange={(e) => { setName(e.target.value); setDirty(true); }} />}</Field>
            <Field label="Description">{(i) => <Input id={i} maxLength={2000} value={description} onChange={(e) => { setDescription(e.target.value); setDirty(true); }} />}</Field>
          </Card>

          {model.steps.length === 0 && <Card className="p-8 text-center text-sm text-slate-500">No steps yet. Add an agent step to begin.</Card>}
          <div className="workflow-timeline">
          {model.steps.map((s, i) => (
            <Card key={s.id} className={`workflow-step workflow-step-${s.type} p-5`}>
              <div className="mb-4 flex items-center gap-3">
                <div className={`rounded-lg p-2 ${s.type === "agent" ? "bg-indigo-50 text-indigo-600" : "bg-amber-50 text-amber-600"}`}>{s.type === "agent" ? <Bot className="h-4 w-4" aria-hidden /> : <CheckSquare className="h-4 w-4" aria-hidden />}</div>
                <div className="min-w-0 flex-1"><span className="text-xs font-medium uppercase tracking-wide text-slate-400">Step {i + 1} · {s.type === "agent" ? "Agent" : "Human approval"}</span> <code className="ml-1 rounded bg-slate-100 px-1.5 text-xs text-slate-500">{s.id}</code></div>
                <Button variant="ghost" size="sm" aria-label="Move step up" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp className="h-4 w-4" /></Button>
                <Button variant="ghost" size="sm" aria-label="Move step down" disabled={i === model.steps.length - 1} onClick={() => move(i, 1)}><ArrowDown className="h-4 w-4" /></Button>
                <Button variant="ghost" size="sm" aria-label={`Delete step ${s.name}`} onClick={() => remove(s.id)}><Trash2 className="h-4 w-4 text-red-500" /></Button>
              </div>
              <div className="space-y-4">
                <Field label="Step name">{(f) => <Input id={f} maxLength={120} value={s.name} onChange={(e) => patchStep(s.id, { name: e.target.value })} />}</Field>
                {s.type === "agent" ? (
                  <>
                    <Field label="Agent" error={!s.agent_id ? "Choose an agent" : null}>{(f) => (
                      <Select id={f} value={s.agent_id} onChange={(e) => patchStep(s.id, { agent_id: e.target.value })}>
                        <option value="" disabled>Select an agent</option>
                        {agentOptions.map((a) => <option key={a.id} value={a.id}>{a.name} (v{a.current_version})</option>)}
                      </Select>)}</Field>
                    <Field label="Prompt" hint="Leave empty to send the workflow input and the previous step's output.">{(f) => <Textarea id={f} rows={4} maxLength={8000} value={s.prompt} onFocus={() => { focusRef.current = { stepId: s.id, field: "prompt" }; }} onChange={(e) => patchStep(s.id, { prompt: e.target.value })} />}</Field>
                    <div className="flex flex-wrap items-center gap-1.5"><span className="text-xs text-slate-500">Insert:</span>{varChips(i).map((v) => <button key={v} type="button" onClick={() => insertVar(s.id, "prompt", v)} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-600 hover:bg-indigo-100 hover:text-indigo-700">{v}</button>)}</div>
                    <div className="grid grid-cols-2 gap-3">
                      <Field label="Max attempts" hint="Retries apply to temporary provider errors.">{(f) => <Input id={f} type="number" min={1} max={5} value={s.max_attempts} onChange={(e) => patchStep(s.id, { max_attempts: Number(e.target.value) })} />}</Field>
                      <Field label="Retry backoff (s)" hint="Doubles each retry.">{(f) => <Input id={f} type="number" min={0} max={30} step={0.5} value={s.backoff} onChange={(e) => patchStep(s.id, { backoff: Number(e.target.value) })} />}</Field>
                    </div>
                  </>
                ) : (
                  <>
                    <Field label="Instructions for the reviewer">{(f) => <Textarea id={f} rows={2} maxLength={4000} value={s.instructions} onChange={(e) => patchStep(s.id, { instructions: e.target.value })} />}</Field>
                    <Field label="Content to review" hint="Defaults to the previous step's output ({{last_output}}).">{(f) => <Textarea id={f} rows={2} maxLength={4000} placeholder="{{last_output}}" value={s.content_template} onFocus={() => { focusRef.current = { stepId: s.id, field: "content_template" }; }} onChange={(e) => patchStep(s.id, { content_template: e.target.value })} />}</Field>
                    <Field label="If rejected" hint="Going back re-runs that step with the reviewer's feedback available as {{feedback}}.">{(f) => (
                      <Select id={f} value={s.rejectTo} onChange={(e) => patchStep(s.id, { rejectTo: e.target.value })}>
                        <option value="">End the run as “Rejected”</option>
                        {model.steps.slice(0, i).map((p) => <option key={p.id} value={p.id}>Go back to “{p.name}”</option>)}
                      </Select>)}</Field>
                  </>
                )}
              </div>
            </Card>
          ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => addStep("agent")}><Plus className="h-4 w-4" aria-hidden />Add agent step</Button>
            <Button variant="secondary" onClick={() => addStep("approval")}><Plus className="h-4 w-4" aria-hidden />Add human approval</Button>
          </div>
        </div>

        <div className="space-y-4">
          <Card className="p-5">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Validation</h2>
            {problems.length === 0 ? <p className="flex items-center gap-2 text-sm text-emerald-700"><CheckCircle2 className="h-4 w-4" aria-hidden />Ready to publish</p> : <ul className="list-disc space-y-1 pl-5 text-sm text-red-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
          </Card>
          <Card className="space-y-3 p-5">
            <div className="flex items-center justify-between"><h2 className="text-sm font-semibold text-slate-900">Run inputs</h2>
              <Button size="sm" variant="secondary" onClick={() => update((m) => ({ ...m, inputs: [...m.inputs, { name: uniqueId("input", new Set(m.inputs.map((x) => x.name))), label: "", type: "string", required: true }] }))}><Plus className="h-3.5 w-3.5" aria-hidden />Add</Button></div>
            {model.inputs.length === 0 && <p className="text-xs text-slate-500">Optional values the user supplies when starting a run. Reference them as {"{{input.name}}"}.</p>}
            {model.inputs.map((f, i) => (
              <div key={i} className="space-y-2 rounded-lg bg-slate-50 p-3">
                <div className="flex gap-2">
                  <Input aria-label="Input name" value={f.name} pattern="[a-zA-Z_][a-zA-Z0-9_]*" onChange={(e) => update((m) => ({ ...m, inputs: m.inputs.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) }))} />
                  <Button variant="ghost" size="sm" aria-label="Remove input" onClick={() => update((m) => ({ ...m, inputs: m.inputs.filter((_, j) => j !== i) }))}><Trash2 className="h-4 w-4 text-red-500" /></Button>
                </div>
                <div className="flex items-center gap-3">
                  <Select aria-label="Input type" value={f.type} onChange={(e) => update((m) => ({ ...m, inputs: m.inputs.map((x, j) => (j === i ? { ...x, type: e.target.value as InputField["type"] } : x)) }))}>
                    <option value="string">Text (short)</option><option value="text">Text (long)</option><option value="number">Number</option><option value="boolean">Yes / No</option></Select>
                  <label className="flex shrink-0 items-center gap-1.5 text-xs text-slate-600"><input type="checkbox" checked={f.required} onChange={(e) => update((m) => ({ ...m, inputs: m.inputs.map((x, j) => (j === i ? { ...x, required: e.target.checked } : x)) }))} />Required</label>
                </div>
              </div>
            ))}
          </Card>
          <Card className="p-5">
            <Field label="Run time limit (seconds)" hint="Optional. Waiting for a human is not counted.">{(i) => <Input id={i} type="number" min={10} max={3600} placeholder="default" value={model.timeout} onChange={(e) => update((m) => ({ ...m, timeout: e.target.value }))} />}</Field>
          </Card>
        </div>
      </div>
    </>
  );
}
