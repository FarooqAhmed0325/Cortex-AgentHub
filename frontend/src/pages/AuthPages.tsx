import { useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Alert, BrandMark, Button, Card, Field, Input, Spinner } from "../components/ui";
import { errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";

function Shell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-center gap-2.5">
          <BrandMark className="h-10 w-10" />
          <span className="text-xl font-semibold tracking-tight text-slate-950">Cortex AgentHub</span>
        </div>
        <Card className="p-6 sm:p-8">
          <h1 className="text-lg font-semibold text-slate-900">{title}</h1>
          <p className="mb-5 mt-1 text-sm text-slate-500">{subtitle}</p>
          {children}
        </Card>
        <p className="mt-4 text-center text-sm text-slate-500">{footer}</p>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { status, login } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (status === "loading") return <Spinner />;
  if (status === "authenticated") return <Navigate to="/" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await login(email, password); nav((loc.state as { from?: string } | null)?.from ?? "/", { replace: true }); }
    catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return (
    <Shell title="Sign in" subtitle="Sign in to manage your agent workflows." footer={<>New here? <Link to="/register" className="font-medium text-slate-800 hover:underline">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Email">{(id) => <Input id={id} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
        <Field label="Password">{(id) => <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
        <Button type="submit" loading={busy} className="w-full">Sign in</Button>
      </form>
    </Shell>
  );
}

export function RegisterPage() {
  const { status, register } = useAuth();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", workspace_name: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (status === "loading") return <Spinner />;
  if (status === "authenticated") return <Navigate to="/" replace />;
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await register({ ...form, workspace_name: form.workspace_name || undefined }); }
    catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return (
    <Shell title="Create your account" subtitle="You will get your own workspace with a Mock LLM provider ready for testing." footer={<>Already registered? <Link to="/login" className="font-medium text-indigo-600 hover:underline">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Full name">{(id) => <Input id={id} required maxLength={120} autoComplete="name" value={form.full_name} onChange={set("full_name")} />}</Field>
        <Field label="Email">{(id) => <Input id={id} type="email" required autoComplete="email" value={form.email} onChange={set("email")} />}</Field>
        <Field label="Password" hint="At least 8 characters with a letter and a digit.">{(id) => <Input id={id} type="password" required minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} />}</Field>
        <Field label="Workspace name (optional)">{(id) => <Input id={id} maxLength={120} placeholder="Acme Operations" value={form.workspace_name} onChange={set("workspace_name")} />}</Field>
        <Button type="submit" loading={busy} className="w-full">Create account</Button>
      </form>
    </Shell>
  );
}
