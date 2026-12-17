import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Alert, Badge, Button, Card, ErrorState, PageHeader, Spinner, Textarea, Toggle, useToast } from "../components/ui";
import { get, patch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useWs } from "../lib/hooks";
import type { Tool } from "../lib/types";

function DomainEditor({ tool, canWrite }: { tool: Tool; canWrite: boolean }) {
  const ws = useWs();
  const qc = useQueryClient();
  const toast = useToast();
  const current = ((tool.config.allowed_domains as string[] | undefined) ?? []).join("\n");
  const [text, setText] = useState(current);
  useEffect(() => setText(current), [current]);
  const save = useMutation({
    mutationFn: () => patch<Tool>(`/tools/${tool.id}`, { config: { allowed_domains: text.split(/\s+/).filter(Boolean) } }),
    onSuccess: () => { toast.success("Allowed domains saved"); void qc.invalidateQueries({ queryKey: [ws, "tools"] }); }, onError: toast.error,
  });
  return (
    <div className="mt-3 space-y-2">
      <label className="block text-xs font-medium text-slate-600" htmlFor={`d-${tool.id}`}>Allowed domains (one per line)</label>
      <Textarea id={`d-${tool.id}`} rows={3} disabled={!canWrite} placeholder="api.example.com" value={text} onChange={(e) => setText(e.target.value)} />
      <p className="text-xs text-slate-500">Only https, only these domains (and subdomains), only public IP addresses. Empty means the tool can reach nothing.</p>
      {canWrite && <Button size="sm" loading={save.isPending} disabled={text === current} onClick={() => save.mutate()}>Save domains</Button>}
    </div>
  );
}

export default function Tools() {
  const ws = useWs();
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const canWrite = can("tools:write");
  const q = useQuery({ queryKey: [ws, "tools"], queryFn: () => get<Tool[]>("/tools") });
  const toggle = useMutation({
    mutationFn: (t: Tool) => patch<Tool>(`/tools/${t.id}`, { is_enabled: !t.is_enabled }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: [ws, "tools"] }); }, onError: toast.error,
  });
  return (
    <>
      <PageHeader title="Tools" description="The tool registry. Agents can only call tools that are enabled here AND assigned to them. Agents never get shell, SQL or free network access." />
      <div className="mb-4"><Alert tone="blue">Tools are built into the platform and run on the server with validated inputs. Disabling a tool immediately blocks it for every agent.</Alert></div>
      {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : (
        <div className="grid gap-4 md:grid-cols-2">
          {q.data!.map((t) => (
            <Card key={t.id} className="p-5">
              <div className="flex items-start justify-between gap-3">
                <div><h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">{t.display_name}<code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-normal text-slate-600">{t.name}</code>{t.risk === "network" && <Badge tone="amber">network</Badge>}</h2>
                  <p className="mt-1 text-sm text-slate-500">{t.description}</p></div>
                <Toggle label={`${t.is_enabled ? "Disable" : "Enable"} ${t.display_name}`} checked={t.is_enabled} disabled={!canWrite} onChange={() => toggle.mutate(t)} />
              </div>
              {t.name === "http_get" && <DomainEditor tool={t} canWrite={canWrite} />}
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
