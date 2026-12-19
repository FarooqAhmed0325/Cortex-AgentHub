import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cpu, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Alert, Badge, Button, Card, ConfirmDialog, EmptyState, ErrorState, Field, Input, MockBadge, Modal, PageHeader, Select, Spinner, Toggle, useToast } from "../components/ui";
import { del, errorMessage, get, patch, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useWs } from "../lib/hooks";
import type { Provider } from "../lib/types";

interface Catalog { provider: string; label: string; default_model: string }

function ProviderForm({ provider, catalog, onClose }: { provider: Provider | null; catalog: Catalog[]; onClose: () => void }) {
  const ws = useWs();
  const qc = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState({ name: provider?.name ?? "", provider: provider?.provider ?? "groq", default_model: provider?.default_model ?? "llama-3.3-70b-versatile", api_key: "" });
  const [error, setError] = useState<string | null>(null);
  const isApiKeyProvider = form.provider === "groq" || form.provider === "openrouter";
  const save = useMutation({
    mutationFn: () => {
      if (provider) return patch<Provider>(`/llm-providers/${provider.id}`, { name: form.name, default_model: form.default_model, ...(form.api_key ? { api_key: form.api_key } : {}) });
      return post<Provider>("/llm-providers", { name: form.name, provider: form.provider, default_model: form.default_model || undefined, api_key: form.api_key || undefined });
    },
    onSuccess: () => { toast.success(provider ? "Provider updated" : "Provider added"); void qc.invalidateQueries({ queryKey: [ws, "providers"] }); onClose(); },
    onError: (e) => setError(errorMessage(e)),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); setError(null); save.mutate(); };
  return (
    <Modal open onClose={onClose} title={provider ? `Edit ${provider.name}` : "Add LLM provider"} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="provider-form" loading={save.isPending}>{provider ? "Save" : "Add provider"}</Button></>}>
      <form id="provider-form" onSubmit={submit} className="space-y-4">
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Name">{(i) => <Input id={i} required maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
                {form.provider !== "mock" && (
          <Field
            label="Model"
            hint={form.provider === "openrouter"
              ? "Use openrouter/free for free model routing."
              : "Model ID used by this provider."}
          >
            {(i) => (
              <Input
                id={i}
                required
                maxLength={120}
                value={form.default_model}
                onChange={(e) => setForm({ ...form, default_model: e.target.value })}
              />
            )}
          </Field>
        )}
        {!provider && <Field label="Provider">{(i) => (
          <Select id={i} value={form.provider} onChange={(e) => { const c = catalog.find((x) => x.provider === e.target.value); setForm({ ...form, provider: e.target.value as "groq" | "openrouter" | "mock", default_model: c?.default_model ?? "" }); }}>
            {catalog.map((c) => <option key={c.provider} value={c.provider}>{c.label}</option>)}
          </Select>)}</Field>}
        {isApiKeyProvider && (
          <Field
            label={provider ? "Replace API key" : form.provider === "openrouter" ? "OpenRouter API key" : "Groq API key"}
            hint={provider
              ? `Current key: ${provider.key_hint ?? "none"}. Leave blank to keep it.`
              : "Stored encrypted on the server. It is never shown again."
            }
          >
            {(i) => (
              <Input
                id={i}
                type="password"
                autoComplete="off"
                required={!provider}
                minLength={provider ? 0 : 8}
                placeholder={provider ? "••••••••" : form.provider === "openrouter" ? "sk-or-v1-…" : "gsk_…"}
                value={form.api_key}
                onChange={(e) => setForm({ ...form, api_key: e.target.value })}
              />
            )}
        </Field>
      )}
        {form.provider === "mock" && <Alert tone="violet" title="Testing only">The Mock provider makes no external calls and returns deterministic text labelled MOCK.</Alert>}
      </form>
    </Modal>
  );
}

export default function Providers() {
  const ws = useWs();
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const canWrite = can("providers:write");
  const [editing, setEditing] = useState<Provider | "new" | null>(null);
  const [toDelete, setToDelete] = useState<Provider | null>(null);
  const [testing, setTesting] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, { ok: boolean; message: string; ms: number }>>({});
  const q = useQuery({ queryKey: [ws, "providers"], queryFn: () => get<Provider[]>("/llm-providers") });
  const catalog = useQuery({ queryKey: [ws, "provider-catalog"], queryFn: () => get<Catalog[]>("/llm-providers/catalog") });
  const refresh = () => qc.invalidateQueries({ queryKey: [ws, "providers"] });
  const toggle = useMutation({ mutationFn: (p: Provider) => patch<Provider>(`/llm-providers/${p.id}`, { is_active: !p.is_active }), onSuccess: () => { void refresh(); }, onError: toast.error });
  const remove = useMutation({ mutationFn: (p: Provider) => del(`/llm-providers/${p.id}`), onSuccess: () => { toast.success("Provider deleted"); setToDelete(null); void refresh(); }, onError: (e) => { toast.error(e); setToDelete(null); } });
  const test = async (p: Provider) => {
    setTesting(p.id);
    try { const r = await post<{ ok: boolean; message: string; latency_ms: number }>(`/llm-providers/${p.id}/test`); setResults((x) => ({ ...x, [p.id]: { ok: r.ok, message: r.message, ms: r.latency_ms } })); }
    catch (e) { toast.error(e); } finally { setTesting(null); }
  };

  return (
    <>
      <PageHeader title="LLM providers" description="Connect model providers. API keys are encrypted at rest on the server and never sent back to the browser."
        actions={canWrite && <Button onClick={() => setEditing("new")}><Plus className="h-4 w-4" aria-hidden />Add provider</Button>} />
      {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.data!.length === 0 ? (
        <Card><EmptyState title="No providers" description="Add Groq (real LLM) or the Mock provider (testing)." /></Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {q.data!.map((p) => (
            <Card key={p.id} className="flex h-full flex-col p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex gap-3"><div className="rounded-lg bg-slate-100 p-2 text-slate-600"><Cpu className="h-5 w-5" aria-hidden /></div>
                  <div className="min-w-0"><h2 className="flex flex-wrap items-center gap-2 text-sm font-semibold text-slate-900">{p.name}{p.is_mock ? <MockBadge /> : <Badge tone="green">{p.provider === "openrouter" ? "OpenRouter" : "Groq"}</Badge>}</h2>
                    <p className="break-words text-xs leading-5 text-slate-500">Default model: {p.default_model}</p></div></div>
                <Toggle label={`${p.is_active ? "Deactivate" : "Activate"} ${p.name}`} checked={p.is_active} disabled={!canWrite} onChange={() => toggle.mutate(p)} />
              </div>
              {results[p.id] && <div className="mt-3"><Alert tone={results[p.id].ok ? "blue" : "red"}>{results[p.id].message} ({results[p.id].ms} ms)</Alert></div>}
              {canWrite && (
                <div className="mt-auto flex flex-wrap gap-2 pt-4">
                  <Button size="sm" variant="secondary" loading={testing === p.id} onClick={() => void test(p)}>Test connection</Button>
                  <Button size="sm" variant="secondary" onClick={() => setEditing(p)}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => setToDelete(p)}>Delete</Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
      {editing && catalog.data && <ProviderForm provider={editing === "new" ? null : editing} catalog={catalog.data} onClose={() => setEditing(null)} />}
      <ConfirmDialog open={!!toDelete} danger title="Delete provider" confirmLabel="Delete" loading={remove.isPending} onClose={() => setToDelete(null)} onConfirm={() => toDelete && remove.mutate(toDelete)} message={<>Delete <strong>{toDelete?.name}</strong>? Providers used by agents cannot be deleted; deactivate them instead.</>} />
    </>
  );
}
