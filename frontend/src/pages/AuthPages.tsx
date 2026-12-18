import { useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Alert, BrandMark, Button, Card, Field, Input, Spinner } from "../components/ui";
import { errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";

function WorkflowIllustration() {
  return (
    <aside className="auth-illustration" aria-label="Illustration of connected workflow steps">
      <div className="auth-illustration-content">
        <p className="mb-3 text-sm font-medium text-amber-300">Workflow orchestration</p>
        <h2 className="max-w-md text-2xl font-medium leading-tight text-white sm:text-3xl">A clear path from agent work to human review</h2>
        <p className="mt-3 max-w-md text-sm leading-6 text-slate-300">Connect specialized agents, route decisions for approval, and keep each step visible.</p>
        <svg className="auth-illustration-svg auth-illustration-desktop mt-8" viewBox="0 0 600 300" role="img" aria-label="Agent step connects to a human approval step, then continues to the next step">
          <rect x="1" y="1" width="598" height="298" rx="12" fill="#172131" stroke="#344255" />
          <path className="workflow-route" pathLength="1" d="M183 150 H217 M383 150 H417" fill="none" stroke="#f59e0b" strokeWidth="3" strokeLinecap="round" />
          <circle cx="200" cy="150" r="3" fill="#f59e0b" />
          <circle cx="400" cy="150" r="3" fill="#f59e0b" />
          <g>
            <rect x="24" y="98" width="160" height="104" rx="8" fill="#f8fafc" />
            <rect x="40" y="114" width="28" height="28" rx="6" fill="#e2e8f0" />
            <path d="M48 128h12M54 122v12" stroke="#315f87" strokeWidth="1.7" strokeLinecap="round" />
            <text x="40" y="164" fill="#64748b" fontSize="11" fontFamily="Inter, sans-serif">Step 01</text>
            <text x="40" y="184" fill="#111827" fontSize="14" fontWeight="600" fontFamily="Inter, sans-serif">Agent task</text>
            <circle cx="164" cy="117" r="4" fill="#16a34a" />
          </g>
          <g>
            <rect x="218" y="98" width="164" height="104" rx="8" fill="#f8fafc" />
            <rect x="234" y="114" width="28" height="28" rx="6" fill="#fef3c7" />
            <path d="M243 128h10M248 123v10" stroke="#a16207" strokeWidth="1.7" strokeLinecap="round" />
            <text x="234" y="164" fill="#64748b" fontSize="11" fontFamily="Inter, sans-serif">Step 02</text>
            <text x="234" y="184" fill="#111827" fontSize="14" fontWeight="600" fontFamily="Inter, sans-serif">Human approval</text>
            <rect x="329" y="112" width="39" height="18" rx="4" fill="#fef3c7" />
            <text x="337" y="125" fill="#854d0e" fontSize="9" fontFamily="Inter, sans-serif">Review</text>
          </g>
          <g>
            <rect x="418" y="98" width="158" height="104" rx="8" fill="#f8fafc" />
            <rect x="434" y="114" width="28" height="28" rx="6" fill="#e2e8f0" />
            <path d="M441 128h14M448 121v14" stroke="#315f87" strokeWidth="1.7" strokeLinecap="round" />
            <text x="434" y="164" fill="#64748b" fontSize="11" fontFamily="Inter, sans-serif">Step 03</text>
            <text x="434" y="184" fill="#111827" fontSize="14" fontWeight="600" fontFamily="Inter, sans-serif">Next step</text>
          </g>
          <text x="24" y="258" fill="#94a3b8" fontSize="11" fontFamily="Inter, sans-serif">Connected steps keep execution easy to follow</text>
          <circle cx="561" cy="256" r="3" fill="#f59e0b" />
        </svg>
        <div className="auth-mobile-flow" role="img" aria-label="Agent task connects to human approval and then the next step">
          <div className="auth-flow-node"><span>01</span><strong>Agent task</strong></div>
          <div className="auth-flow-node auth-flow-review"><span>02</span><strong>Human approval</strong></div>
          <div className="auth-flow-node"><span>03</span><strong>Next step</strong></div>
        </div>
      </div>
    </aside>
  );
}

function Shell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <main className="auth-shell">
      <div className="auth-layout">
        <section className="auth-form-column">
          <div className="auth-brand">
            <BrandMark className="h-9 w-9" />
            <span className="text-lg font-semibold tracking-tight text-slate-950">Cortex AgentHub</span>
          </div>
          <Card className="auth-form-card p-0">
            <h1 className="text-slate-900">{title}</h1>
            <p className="text-sm text-slate-500">{subtitle}</p>
            {children}
          </Card>
          <p className="auth-footer text-sm text-slate-500">{footer}</p>
        </section>
        <WorkflowIllustration />
      </div>
    </main>
  );
}

function PasswordInput({ id, value, onChange, autoComplete, required = false, minLength }: {
  id: string; value: string; onChange: (event: ChangeEvent<HTMLInputElement>) => void;
  autoComplete: string; required?: boolean; minLength?: number;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="relative">
      <Input className="auth-login-input pr-11" id={id} type={visible ? "text" : "password"} autoComplete={autoComplete} required={required} minLength={minLength} value={value} onChange={onChange} />
      <button type="button" className="absolute inset-y-0 right-0 inline-flex w-11 items-center justify-center rounded-r-lg text-slate-500 hover:text-slate-800 focus-visible:outline-2 focus-visible:outline-slate-700" aria-label={visible ? "Hide password" : "Show password"} aria-pressed={visible} onClick={() => setVisible((shown) => !shown)}>
        {visible ? <EyeOff className="h-4 w-4" aria-hidden /> : <Eye className="h-4 w-4" aria-hidden />}
      </button>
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
      <form onSubmit={submit}>
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Email">{(id) => <Input className="auth-login-input" id={id} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
        <Field label="Password">{(id) => <PasswordInput id={id} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
        <Button type="submit" loading={busy} className="auth-login-submit w-full">Sign in</Button>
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
    <Shell title="Create your account" subtitle="You will get your own workspace with a Mock LLM provider ready for testing." footer={<>Already registered? <Link to="/login" className="font-medium text-slate-800 hover:underline">Sign in</Link></>}>
      <form onSubmit={submit}>
        {error && <Alert tone="red">{error}</Alert>}
        <Field label="Full name">{(id) => <Input id={id} required maxLength={120} autoComplete="name" value={form.full_name} onChange={set("full_name")} />}</Field>
        <Field label="Email">{(id) => <Input id={id} type="email" required autoComplete="email" value={form.email} onChange={set("email")} />}</Field>
        <Field label="Password" hint="At least 8 characters with a letter and a digit.">{(id) => <PasswordInput id={id} required minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} />}</Field>
        <Field label="Workspace name (optional)">{(id) => <Input id={id} maxLength={120} placeholder="Acme Operations" value={form.workspace_name} onChange={set("workspace_name")} />}</Field>
        <Button type="submit" loading={busy} className="w-full">Create account</Button>
      </form>
    </Shell>
  );
}
