import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Badge, Button, Card, ErrorState, Field, Input, MockBadge, PageHeader, Select, Spinner, Textarea, Toggle, useToast } from "../components/ui";
import { errorMessage, get, patch, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Agent, AgentConfig, Provider, Tool } from "../lib/types";

interface Form {
  name: string; description: string; role: string; system_instructions: string; provider_config_id: string; model: string;
  temperature: number; max_tokens: number; timeout_seconds: number; max_tool_iterations: number; tool_ids: string[]; is_active: boolean;
}
const blank: Form = { name: "", description: "", role: "", system_instructions: "", provider_config_id: "", model: "", temperature: 0.2, max_tokens: 1024, timeout_seconds: 60, max_tool_iterations: 5, tool_ids: [], is_active: true };

export default function AgentEditor() {
  const { id } = useParams();
  const isNew = !id;
  const ws = useWs();
  const { can } = useAuth();
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState<Form>(blank);
  const [error, setError] = useState<string | null>(null);
  const canWrite = can("agents:write");

  const agent = useQuery({ queryKey: [ws, "agent", id], queryFn: () => get<Agent>(`/agents/${id}`), enabled: !isNew });
  const versions = useQuery({ queryKey: [ws, "agent-versions", id], queryFn: () => get<AgentConfig[]>(`/agents/${id}/versions`), enabled: !isNew });
  const providers = useQuery({ queryKey: [ws, "providers"], queryFn: () => get<Provider[]>("/llm-providers"), enabled: can("providers:read") });
  const tools = useQuery({ queryKey: [ws, "tools"], queryFn: () => get<Tool[]>("/tools") });

  useEffect(() => {
    if (agent.data) {
      const a = agent.data;
      setForm({ name: a.name, description: a.description, role: a.config.role, system_instructions: a.config.system_instructions, provider_config_id: a.config.provider_config_id ?? "", model: a.config.model ?? "", temperature: a.config.temperature, max_tokens: a.config.max_tokens, timeout_seconds: a.config.timeout_seconds, max_tool_iterations: a.config.max_tool_iterations, tool_ids: a.config.tools.map((t) => t.id), is_active: a.is_active });
    }
  }, [agent.data]);
  useEffect(() => {
    if (isNew && providers.data && !form.provider_config_id) {
      const first = providers.data.find((p) => p.is_active);
      if (first) setForm((f) => ({ ...f, provider_config_id: first.id }));
    }
  }, [isNew, providers.data, form.provider_config_id]);

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));
  const save = useMutation({
    mutationFn: () => {
      const body = { ...form, model: form.model.trim() || null };
      return isNew ? post<Agent>("/agents", body) : patch<Agent>(`/agents/${id}`, body);
    },
    onSuccess: (a) => {
      toast.success(isNew ? "Agent created" : `Saved (version ${a.current_version})`);
      void qc.invalidateQueries({ queryKey: [ws, "agents"] });
      void qc.invalidateQueries({ queryKey: [ws, "agent", id] });
      void qc.invalidateQueries({ queryKey: [ws, "agent-versions", id] });
      if (isNew) nav(`/agents/${a.id}`, { replace: true });
    },
    onError: (e) => setError(errorMessage(e)),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); setError(null); save.mutate(); };

  if (!isNew && agent.isLoading) return <Spinner />;
  if (!isNew && agent.isError) return <ErrorState error={agent.error} retry={() => agent.refetch()} />;
  const provider = providers.data?.find((p) => p.id === form.provider_config_id);
  const toggleTool = (tid: string) => set("tool_ids", form.tool_ids.includes(tid) ? form.tool_ids.filter((x) => x !== tid) : [...form.tool_ids, tid]);

  return (
    <>
      <PageHeader title={isNew ? "New agent" : agent.data?.name ?? "Agent"} description={isNew ? "Define who the agent is and what it may do." : `Current version v${agent.data?.current_version}. Saving configuration changes creates a new version.`}
        actions={<Link to="/agents"><Button variant="secondary">Back to agents</Button></Link>} />
      {!canWrite && <div className="mb-4"><Alert tone="blue">You have read-only access to agents.</Alert></div>}
      <form onSubmit={submit} className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card className="space-y-4 p-5">
            <h2 className="text-sm font-semibold text-slate-900">Identity</h2>
            <Field label="Name">{(i) => <Input id={i} required maxLength={120} disabled={!canWrite} value={form.name} onChange={(e) => set("name", e.target.value)} />}</Field>
            <Field label="Description">{(i) => <Input id={i} maxLength={2000} disabled={!canWrite} value={form.description} onChange={(e) => set("description", e.target.value)} />}</Field>
            <Field label="Role / purpose" hint="Prepended to the instructions, e.g. “Senior market analyst”.">{(i) => <Input id={i} maxLength={200} disabled={!canWrite} value={form.role} onChange={(e) => set("role", e.target.value)} />}</Field>
            <Field label="System instructions" hint="Tell the agent how to behave and what a good answer looks like.">{(i) => <Textarea id={i} required rows={8} maxLength={8000} disabled={!canWrite} value={form.system_instructions} onChange={(e) => set("system_instructions", e.target.value)} />}</Field>
          </Card>
          <Card className="space-y-3 p-5">
            <h2 className="text-sm font-semibold text-slate-900">Tools</h2>
            <p className="text-xs text-slate-500">The agent can call only the tools ticked here (and enabled for the workspace). Nothing else can run.</p>
            {tools.isLoading ? <Spinner /> : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {tools.data?.map((t) => (
                  <li key={t.id}>
                    <label className={`flex cursor-pointer gap-3 rounded-lg p-3 ring-1 ring-inset ${form.tool_ids.includes(t.id) ? "bg-indigo-50 ring-indigo-300" : "ring-slate-200"} ${!t.is_enabled ? "opacity-60" : ""}`}>
                      <input type="checkbox" className="mt-1" disabled={!canWrite} checked={form.tool_ids.includes(t.id)} onChange={() => toggleTool(t.id)} />
                      <span><span className="flex items-center gap-2 text-sm font-medium text-slate-800">{t.display_name}{t.risk === "network" && <Badge tone="amber">network</Badge>}{!t.is_enabled && <Badge>disabled</Badge>}</span><span className="block text-xs text-slate-500">{t.description}</span></span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="space-y-6">
          <Card className="space-y-4 p-5">
            <h2 className="text-sm font-semibold text-slate-900">Model</h2>
            <Field label="LLM provider">{(i) => (
              <Select id={i} required disabled={!canWrite} value={form.provider_config_id} onChange={(e) => set("provider_config_id", e.target.value)}>
                <option value="" disabled>Select a provider</option>
                {providers.data?.map((p) => <option key={p.id} value={p.id} disabled={!p.is_active}>{p.name}{p.is_mock ? " (mock)" : ""}{!p.is_active ? " - inactive" : ""}</option>)}
              </Select>)}</Field>
            {provider?.is_mock && <Alert tone="violet" title="Mock provider">Outputs are deterministic test text, not real LLM responses. Executions are labelled MOCK everywhere.</Alert>}
            <Field label="Model override" hint={`Leave empty to use ${provider?.default_model ?? "the provider default"}.`}>{(i) => <Input id={i} maxLength={120} disabled={!canWrite} value={form.model} onChange={(e) => set("model", e.target.value)} />}</Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Temperature">{(i) => <Input id={i} type="number" min={0} max={2} step={0.1} disabled={!canWrite} value={form.temperature} onChange={(e) => set("temperature", Number(e.target.value))} />}</Field>
              <Field label="Max tokens">{(i) => <Input id={i} type="number" min={16} max={8192} disabled={!canWrite} value={form.max_tokens} onChange={(e) => set("max_tokens", Number(e.target.value))} />}</Field>
              <Field label="Timeout (s)">{(i) => <Input id={i} type="number" min={5} max={300} disabled={!canWrite} value={form.timeout_seconds} onChange={(e) => set("timeout_seconds", Number(e.target.value))} />}</Field>
              <Field label="Max tool rounds">{(i) => <Input id={i} type="number" min={0} max={10} disabled={!canWrite} value={form.max_tool_iterations} onChange={(e) => set("max_tool_iterations", Number(e.target.value))} />}</Field>
            </div>
            {!isNew && <div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-700">Active</span><Toggle label="Agent active" checked={form.is_active} disabled={!canWrite} onChange={(v) => set("is_active", v)} /></div>}
          </Card>
          {error && <Alert tone="red">{error}</Alert>}
          {canWrite && <Button type="submit" loading={save.isPending} className="w-full">{isNew ? "Create agent" : "Save changes"}</Button>}
          {!isNew && versions.data && (
            <Card className="p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">Version history</h2>
              <ul className="space-y-2 text-sm">{versions.data.map((v) => (
                <li key={v.version} className="flex items-center justify-between"><span>v{v.version} {v.version === agent.data?.current_version && <Badge tone="green">current</Badge>} {v.provider_name && /mock/i.test(v.provider_name) && <MockBadge />}</span><span className="text-xs text-slate-500">{fmtDate(v.created_at)}</span></li>
              ))}</ul>
              <p className="mt-3 text-xs text-slate-500">Published workflows stay pinned to the version they were published with. Republish a workflow to adopt a newer agent version.</p>
            </Card>
          )}
        </div>
      </form>
    </>
  );
}
