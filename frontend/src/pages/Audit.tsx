import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Card, EmptyState, ErrorState, Input, PageHeader, Pager, Spinner, Table, td, th } from "../components/ui";
import { get } from "../lib/api";
import { fmtDate } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { AuditEntry, Page } from "../lib/types";

const LIMIT = 50;
export default function Audit() {
  const ws = useWs();
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [offset, setOffset] = useState(0);
  const qs = `limit=${LIMIT}&offset=${offset}${action ? `&action=${encodeURIComponent(action)}` : ""}${actor ? `&actor=${encodeURIComponent(actor)}` : ""}`;
  const q = useQuery({ queryKey: [ws, "audit", qs], queryFn: () => get<Page<AuditEntry>>(`/audit-logs?${qs}`), placeholderData: (p) => p });
  return (
    <>
      <PageHeader title="Audit log" description="Security-relevant actions in this workspace. Secrets are never recorded."
        actions={<><Input aria-label="Filter by action" placeholder="Action, e.g. run.cancel" value={action} onChange={(e) => { setAction(e.target.value); setOffset(0); }} />
          <Input aria-label="Filter by actor email" placeholder="Actor email" value={actor} onChange={(e) => { setActor(e.target.value); setOffset(0); }} /></>} />
      <Card>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.data!.items.length === 0 ? <EmptyState title="No audit entries" /> : (
          <>
            <Table>
              <thead className="bg-slate-50"><tr><th className={th}>When</th><th className={th}>Actor</th><th className={th}>Action</th><th className={th}>Resource</th><th className={th}>Details</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{q.data!.items.map((a) => (
                <tr key={a.id}>
                  <td className={td + " whitespace-nowrap"}>{fmtDate(a.created_at)}</td><td className={td}>{a.actor_email ?? "system"}</td>
                  <td className={td}><Badge>{a.action}</Badge></td>
                  <td className={td}>{a.resource_type}<p className="font-mono text-xs text-slate-400">{a.resource_id?.slice(0, 8)}</p></td>
                  <td className={td}><code className="break-all text-xs text-slate-500">{a.data ? JSON.stringify(a.data) : ""}</code></td>
                </tr>))}</tbody>
            </Table>
            <Pager total={q.data!.total} limit={LIMIT} offset={offset} onChange={setOffset} />
          </>)}
      </Card>
    </>
  );
}
