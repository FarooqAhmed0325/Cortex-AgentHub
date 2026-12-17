import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Badge, Button, Card, EmptyState, ErrorState, Field, PageHeader, Pager, Spinner, Tabs, Textarea, useToast } from "../components/ui";
import { errorMessage, get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate, timeAgo } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Approval, Page } from "../lib/types";

/** Approve/reject form for one approval. A rejection must carry a comment (the next pass receives it as {{feedback}}). */
export function ApprovalDecision({ approval }: { approval: Approval }) {
  const ws = useWs();
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const decide = useMutation({
    mutationFn: (decision: "approve" | "reject") => post<Approval>(`/approvals/${approval.id}/decision`, { decision, comment }),
    onSuccess: (_a, d) => { toast.success(d === "approve" ? "Approved - the run will resume" : "Rejected"); void qc.invalidateQueries({ queryKey: [ws] }); },
    onError: (e) => { setError(errorMessage(e)); void qc.invalidateQueries({ queryKey: [ws, "approvals"] }); },
  });
  const allowed = can("approvals:decide");
  const reject = () => { if (!comment.trim()) { setError("A comment is required when rejecting."); return; } setError(null); decide.mutate("reject"); };
  return (
    <Card className="border-amber-300 p-5">
      <div className="mb-3 flex items-center gap-2"><h3 className="font-semibold text-slate-900">{approval.title}</h3><Badge tone="amber">Waiting for you</Badge></div>
      {approval.instructions && <p className="mb-3 text-sm text-slate-600">{approval.instructions}</p>}
      <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Content to review</p>
      <pre className="mb-4 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 font-mono text-xs text-slate-700">{approval.content}</pre>
      {error && <div className="mb-3"><Alert tone="red">{error}</Alert></div>}
      {allowed ? (
        <>
          <Field label="Comment" hint="Required for rejection; shared with the next pass.">{(i) => <Textarea id={i} rows={2} maxLength={4000} value={comment} onChange={(e) => setComment(e.target.value)} />}</Field>
          <div className="mt-3 flex gap-2">
            <Button loading={decide.isPending && decide.variables === "approve"} disabled={decide.isPending} onClick={() => { setError(null); decide.mutate("approve"); }}>Approve</Button>
            <Button variant="danger" loading={decide.isPending && decide.variables === "reject"} disabled={decide.isPending} onClick={reject}>Reject</Button>
          </div>
        </>
      ) : <p className="text-sm text-slate-500">You do not have permission to decide approvals.</p>}
    </Card>
  );
}

const LIMIT = 20;
export default function Approvals() {
  const ws = useWs();
  const [tab, setTab] = useState<"pending" | "decided">("pending");
  const [offset, setOffset] = useState(0);
  const pending = useQuery({ queryKey: [ws, "approvals", "pending"], queryFn: () => get<Page<Approval>>("/approvals?status=pending&limit=100"), refetchInterval: 5000 });
  const decided = useQuery({
    queryKey: [ws, "approvals", "decided", offset], enabled: tab === "decided",
    queryFn: () => get<Page<Approval>>(`/approvals?limit=${LIMIT}&offset=${offset}`), placeholderData: (p) => p,
  });
  const list = tab === "pending" ? pending : decided;
  const items = tab === "pending" ? pending.data?.items : decided.data?.items.filter((a) => a.status !== "pending");
  return (
    <>
      <PageHeader title="Approval inbox" description="Workflow runs paused for a human decision. No worker is held while waiting." />
      <div className="mb-4"><Tabs value={tab} onChange={(t) => { setTab(t); setOffset(0); }} tabs={[{ value: "pending", label: "Pending", count: pending.data?.total }, { value: "decided", label: "Decided" }]} /></div>
      {list.isLoading ? <Spinner /> : list.isError ? <ErrorState error={list.error} retry={() => list.refetch()} /> : !items || items.length === 0 ? (
        <Card><EmptyState title={tab === "pending" ? "Nothing waiting for approval" : "No decisions yet"} description={tab === "pending" ? "When a run reaches a human approval step it will appear here." : undefined} /></Card>
      ) : (
        <div className="space-y-4">
          {tab === "pending" ? items.map((a) => (
            <div key={a.id}><p className="mb-1 text-xs text-slate-500">{a.workflow_name} · requested {timeAgo(a.requested_at)} · <Link className="text-indigo-600 hover:underline" to={`/runs/${a.run_id}`}>view run</Link></p><ApprovalDecision approval={a} /></div>
          )) : (
            <>
              {items.map((a) => (
                <Card key={a.id} className="p-4">
                  <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{a.title}</span><Badge tone={a.status === "approved" ? "green" : a.status === "rejected" ? "red" : "slate"}>{a.status}</Badge>
                    <span className="ml-auto text-xs text-slate-500">{a.decided_by_name} · {fmtDate(a.decided_at)}</span></div>
                  {a.comment && <p className="mt-2 text-sm text-slate-600">“{a.comment}”</p>}
                  <Link className="mt-2 inline-block text-xs text-indigo-600 hover:underline" to={`/runs/${a.run_id}`}>View run</Link>
                </Card>))}
              <Pager total={decided.data!.total} limit={LIMIT} offset={offset} onChange={setOffset} />
            </>
          )}
        </div>
      )}
    </>
  );
}
