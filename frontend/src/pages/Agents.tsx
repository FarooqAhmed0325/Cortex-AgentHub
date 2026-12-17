import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorState, Input, MockBadge, PageHeader, Spinner, Table, td, th, Toggle, useToast } from "../components/ui";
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
      <Card>
        <div className="border-b border-slate-200 p-4"><Input aria-label="Search agents" placeholder="Search agents…" value={search} onChange={(e) => setSearch(e.target.value)} className="max-w-xs" /></div>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : agents.length === 0 ? (
          <EmptyState title={search ? "No agents match your search" : "No agents yet"} description={search ? undefined : "Create your first agent to start building workflows."}
            action={!search && canWrite ? <Link to="/agents/new"><Button><Bot className="h-4 w-4" aria-hidden />Create agent</Button></Link> : undefined} />
        ) : (
          <Table>
            <thead className="bg-slate-50"><tr><th className={th}>Name</th><th className={th}>Provider / model</th><th className={th}>Tools</th><th className={th}>Version</th><th className={th}>Active</th><th className={th}><span className="sr-only">Actions</span></th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {agents.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50">
                  <td className={td}><Link to={`/agents/${a.id}`} className="font-medium text-indigo-600 hover:underline">{a.name}</Link>{a.description && <p className="max-w-xs truncate text-xs text-slate-500">{a.description}</p>}</td>
                  <td className={td}>{a.config.provider_name ?? "-"} {a.config.provider_config_id && mockIds.has(a.config.provider_config_id) && <MockBadge />}<p className="text-xs text-slate-500">{a.config.model ?? "provider default"}</p></td>
                  <td className={td}>{a.config.tools.length ? <div className="flex flex-wrap gap-1">{a.config.tools.map((t) => <Badge key={t.id}>{t.display_name}</Badge>)}</div> : <span className="text-slate-400">none</span>}</td>
                  <td className={td}>v{a.current_version}</td>
                  <td className={td}><Toggle label={`${a.is_active ? "Deactivate" : "Activate"} ${a.name}`} checked={a.is_active} disabled={!canWrite} onChange={() => toggle.mutate(a)} /></td>
                  <td className={td + " text-right"}>{canWrite && <Button variant="ghost" size="sm" onClick={() => setToDelete(a)}>Delete</Button>}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      <ConfirmDialog open={!!toDelete} danger title="Delete agent" confirmLabel="Delete" loading={remove.isPending} onClose={() => setToDelete(null)} onConfirm={() => toDelete && remove.mutate(toDelete)}
        message={<>Delete <strong>{toDelete?.name}</strong>? Agents used by a workflow cannot be deleted; deactivate them instead.</>} />
    </>
  );
}
