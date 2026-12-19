import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorState, Input, MockBadge, PageHeader, Spinner, Toggle, useToast } from "../components/ui";
import { del, get, patch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useWs } from "../lib/hooks";
import type { Agent, Provider } from "../lib/types";

export default function Agents() {
  const ws = useWs();
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [toDelete, setToDelete] = useState<Agent | null>(null);
  const q = useQuery({ queryKey: [ws, "agents"], queryFn: () => get<Agent[]>("/agents") });
  const providers = useQuery({ queryKey: [ws, "providers"], queryFn: () => get<Provider[]>("/llm-providers"), enabled: can("providers:read") });
  const toggle = useMutation({
    mutationFn: (a: Agent) => patch<Agent>(`/agents/${a.id}`, { is_active: !a.is_active }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: [ws, "agents"] }); }, onError: toast.error,
  });
  const remove = useMutation({
    mutationFn: (a: Agent) => del(`/agents/${a.id}`),
    onSuccess: () => { toast.success("Agent deleted"); setToDelete(null); void qc.invalidateQueries({ queryKey: [ws, "agents"] }); },
    onError: (e) => { toast.error(e); setToDelete(null); },
  });
  const mockIds = new Set((providers.data ?? []).filter((p) => p.is_mock).map((p) => p.id));
  const agents = (q.data ?? []).filter((a) => a.name.toLowerCase().includes(search.toLowerCase()));
  const canWrite = can("agents:write");

  return (
    <>
      <PageHeader title="Agents" description="Specialized AI agents. Each has instructions, an LLM provider and an explicit set of tools it may call."
        actions={canWrite && <Link to="/agents/new"><Button><Plus className="h-4 w-4" aria-hidden />New agent</Button></Link>} />
      <Card className="agent-roster">
        <div className="border-b border-slate-200 p-4"><Input aria-label="Search agents" placeholder="Search agents…" value={search} onChange={(e) => setSearch(e.target.value)} className="max-w-xs" /></div>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : agents.length === 0 ? (
          <EmptyState title={search ? "No agents match your search" : "No agents yet"} description={search ? undefined : "Create your first agent to start building workflows."}
            action={!search && canWrite ? <Link to="/agents/new"><Button><Bot className="h-4 w-4" aria-hidden />Create agent</Button></Link> : undefined} />
        ) : (
          <div className="divide-y divide-slate-100">
            {agents.map((a) => (
              <article key={a.id} className="agent-row">
                <div className="agent-identity">
                  <span className="agent-mark"><Bot className="h-5 w-5" aria-hidden /></span>
                  <div className="min-w-0">
                    <Link to={`/agents/${a.id}`} className="font-medium text-slate-900 hover:text-slate-700 hover:underline">{a.name}</Link>
                    {a.description && <p className="mt-1 max-w-2xl text-sm leading-5 text-slate-600">{a.description}</p>}
                    <p className="mt-2 text-xs text-slate-500">{a.config.provider_name ?? "No provider"} <span aria-hidden>·</span> {a.config.model ?? "Provider default"} {a.config.provider_config_id && mockIds.has(a.config.provider_config_id) && <MockBadge />}</p>
                  </div>
                </div>
                <div className="agent-tools">
                  <span className="text-xs text-slate-500">Tools</span>
                  {a.config.tools.length ? <div className="flex flex-wrap gap-1.5">{a.config.tools.map((tool) => <Badge key={tool.id}>{tool.display_name}</Badge>)}</div> : <span className="text-sm text-slate-400">None assigned</span>}
                </div>
                <div className="agent-controls">
                  <Badge tone={a.is_active ? "green" : "slate"}>{a.is_active ? "Active" : "Inactive"}</Badge>
                  <span className="text-xs tabular-nums text-slate-500">v{a.current_version}</span>
                  <Toggle label={`${a.is_active ? "Deactivate" : "Activate"} ${a.name}`} checked={a.is_active} disabled={!canWrite} onChange={() => toggle.mutate(a)} />
                  {canWrite && <Button variant="ghost" size="sm" onClick={() => setToDelete(a)}>Delete</Button>}
                </div>
              </article>
            ))}
          </div>
        )}
      </Card>
      <ConfirmDialog open={!!toDelete} danger title="Delete agent" confirmLabel="Delete" loading={remove.isPending} onClose={() => setToDelete(null)} onConfirm={() => toDelete && remove.mutate(toDelete)}
        message={<>Delete <strong>{toDelete?.name}</strong>? Agents used by a workflow cannot be deleted; deactivate them instead.</>} />
    </>
  );
}
