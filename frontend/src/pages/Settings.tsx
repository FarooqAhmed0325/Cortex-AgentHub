import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Alert, Badge, Button, Card, ConfirmDialog, ErrorState, Field, Input, Modal, PageHeader, Spinner, Table, td, th, useToast } from "../components/ui";
import { del, get, patch, post, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate } from "../lib/format";
import { useWs } from "../lib/hooks";
import type { Member, User } from "../lib/types";

const ROLES = [
  { value: "admin", label: "Admin", hint: "Everything, including members" }, { value: "designer", label: "Designer", hint: "Agents, tools, providers, workflows" },
  { value: "approver", label: "Approver", hint: "Decide approvals" }, { value: "operator", label: "Operator", hint: "Run and monitor workflows" },
];

function RolePicker({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  return (
    <fieldset className="space-y-1.5"><legend className="sr-only">Roles</legend>
      {ROLES.map((r) => (
        <label key={r.value} className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={value.includes(r.value)}
          onChange={(e) => onChange(e.target.checked ? [...value, r.value] : value.filter((x) => x !== r.value))} />
          <span><span className="font-medium text-slate-800">{r.label}</span> <span className="text-xs text-slate-500">{r.hint}</span></span></label>))}
    </fieldset>
  );
}

function Profile() {
  const { me, reloadMe } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(me?.user.full_name ?? "");
  const [cur, setCur] = useState(""); const [next, setNext] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);
  const saveName = useMutation({ mutationFn: () => patch<User>("/auth/me", { full_name: name }), onSuccess: async () => { await reloadMe(); toast.success("Profile updated"); }, onError: toast.error });
  const changePw = useMutation({
    mutationFn: () => post("/auth/change-password", { current_password: cur, new_password: next }),
    onSuccess: () => { setCur(""); setNext(""); setPwError(null); toast.success("Password changed"); }, onError: (e) => setPwError(errorMessage(e)),
  });
  return (
    <div className="grid gap-6 md:grid-cols-2">
      <Card className="p-5"><h2 className="mb-4 font-semibold text-slate-900">Profile</h2>
        <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); saveName.mutate(); }}>
          <Field label="Email">{(i) => <Input id={i} value={me?.user.email ?? ""} disabled />}</Field>
          <Field label="Full name">{(i) => <Input id={i} required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
          <Button type="submit" loading={saveName.isPending}>Save</Button></form></Card>
      <Card className="p-5"><h2 className="mb-4 font-semibold text-slate-900">Change password</h2>
        <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); setPwError(null); changePw.mutate(); }}>
          {pwError && <Alert tone="red">{pwError}</Alert>}
          <Field label="Current password">{(i) => <Input id={i} type="password" autoComplete="current-password" required value={cur} onChange={(e) => setCur(e.target.value)} />}</Field>
          <Field label="New password" hint="At least 8 characters, with letters and numbers.">{(i) => <Input id={i} type="password" autoComplete="new-password" required minLength={8} value={next} onChange={(e) => setNext(e.target.value)} />}</Field>
          <Button type="submit" loading={changePw.isPending}>Change password</Button>
          <p className="text-xs text-slate-500">Changing your password signs out your other sessions.</p></form></Card>
    </div>
  );
}

function WorkspaceCard() {
  const { membership, can, reloadMe, switchWorkspace } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(membership?.workspace_name ?? "");
  const [newName, setNewName] = useState("");
  useEffect(() => setName(membership?.workspace_name ?? ""), [membership?.workspace_name]);
  const rename = useMutation({ mutationFn: () => patch("/workspace", { name }), onSuccess: async () => { await reloadMe(); toast.success("Workspace renamed"); }, onError: toast.error });
  const create = useMutation({
    mutationFn: () => post<{ workspace_id: string }>("/workspaces", { name: newName }),
    onSuccess: async (m) => { await reloadMe(); setNewName(""); switchWorkspace(m.workspace_id); toast.success("Workspace created"); }, onError: toast.error,
  });
  return (
    <div className="grid gap-6 md:grid-cols-2">
      <Card className="p-5"><h2 className="mb-4 font-semibold text-slate-900">Current workspace</h2>
        <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); rename.mutate(); }}>
          <Field label="Name">{(i) => <Input id={i} required maxLength={120} value={name} disabled={!can("workspace:update")} onChange={(e) => setName(e.target.value)} />}</Field>
          <div className="flex flex-wrap gap-1">{membership?.roles.map((r) => <Badge key={r} tone="indigo">{r}</Badge>)}</div>
          {can("workspace:update") ? <Button type="submit" loading={rename.isPending}>Rename</Button> : <p className="text-xs text-slate-500">Only admins can rename the workspace.</p>}</form></Card>
      <Card className="p-5"><h2 className="mb-4 font-semibold text-slate-900">Create another workspace</h2>
        <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
          <Field label="Name" hint="Workspaces are fully isolated from each other.">{(i) => <Input id={i} required maxLength={120} value={newName} onChange={(e) => setNewName(e.target.value)} />}</Field>
          <Button type="submit" loading={create.isPending}>Create workspace</Button></form></Card>
    </div>
  );
}

function Members() {
  const ws = useWs();
  const qc = useQueryClient();
  const toast = useToast();
  const { can, me } = useAuth();
  const manage = can("members:manage");
  const [adding, setAdding] = useState(false); const [editing, setEditing] = useState<Member | null>(null); const [removing, setRemoving] = useState<Member | null>(null);
  const [email, setEmail] = useState(""); const [roles, setRoles] = useState<string[]>(["operator"]); const [error, setError] = useState<string | null>(null);
  const q = useQuery({ queryKey: [ws, "members"], queryFn: () => get<Member[]>("/members") });
  const refresh = () => qc.invalidateQueries({ queryKey: [ws, "members"] });
  const add = useMutation({ mutationFn: () => post("/members", { email, roles }), onSuccess: () => { toast.success("Member added"); setAdding(false); setEmail(""); setRoles(["operator"]); void refresh(); }, onError: (e) => setError(errorMessage(e)) });
  const save = useMutation({ mutationFn: () => patch(`/members/${editing!.id}`, { roles }), onSuccess: () => { toast.success("Roles updated"); setEditing(null); void refresh(); }, onError: (e) => setError(errorMessage(e)) });
  const remove = useMutation({ mutationFn: () => del(`/members/${removing!.id}`), onSuccess: () => { toast.success("Member removed"); setRemoving(null); void refresh(); }, onError: (e) => { toast.error(e); setRemoving(null); } });
  return (
    <Card>
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4"><h2 className="font-semibold text-slate-900">Members</h2>
        {manage && <Button size="sm" onClick={() => { setError(null); setRoles(["operator"]); setAdding(true); }}>Add member</Button>}</div>
      {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : (
        <Table><thead className="bg-slate-50"><tr><th className={th}>Name</th><th className={th}>Email</th><th className={th}>Roles</th><th className={th}>Joined</th><th className={th}><span className="sr-only">Actions</span></th></tr></thead>
          <tbody className="divide-y divide-slate-100">{q.data!.map((m) => (
            <tr key={m.id}><td className={td + " font-medium"}>{m.full_name}{m.user_id === me?.user.id && <span className="ml-1 text-xs text-slate-400">(you)</span>}</td><td className={td}>{m.email}</td>
              <td className={td}><div className="flex flex-wrap gap-1">{m.roles.map((r) => <Badge key={r} tone="indigo">{r}</Badge>)}</div></td><td className={td}>{fmtDate(m.created_at)}</td>
              <td className={td + " text-right whitespace-nowrap"}>{manage && <><Button size="sm" variant="ghost" onClick={() => { setError(null); setRoles(m.roles); setEditing(m); }}>Edit roles</Button><Button size="sm" variant="ghost" onClick={() => setRemoving(m)}>Remove</Button></>}</td></tr>))}</tbody></Table>)}
      <Modal open={adding} onClose={() => setAdding(false)} title="Add member" footer={<><Button variant="secondary" onClick={() => setAdding(false)}>Cancel</Button><Button type="submit" form="add-member" loading={add.isPending} disabled={roles.length === 0}>Add</Button></>}>
        <form id="add-member" className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); setError(null); add.mutate(); }}>
          {error && <Alert tone="red">{error}</Alert>}
          <Field label="Email" hint="The person must already have registered an account.">{(i) => <Input id={i} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}</Field><RolePicker value={roles} onChange={setRoles} /></form></Modal>
      <Modal open={!!editing} onClose={() => setEditing(null)} title={`Roles for ${editing?.full_name ?? ""}`} footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button loading={save.isPending} disabled={roles.length === 0} onClick={() => { setError(null); save.mutate(); }}>Save</Button></>}>
        {error && <div className="mb-3"><Alert tone="red">{error}</Alert></div>}<RolePicker value={roles} onChange={setRoles} /></Modal>
      <ConfirmDialog open={!!removing} danger title="Remove member" confirmLabel="Remove" loading={remove.isPending} onClose={() => setRemoving(null)} onConfirm={() => remove.mutate()} message={<>Remove <strong>{removing?.full_name}</strong> from this workspace?</>} />
    </Card>
  );
}

export default function Settings() {
  return (<><PageHeader title="Settings" description="Your account, workspace and team." /><div className="space-y-6"><Profile /><WorkspaceCard /><Members /></div></>);
}
