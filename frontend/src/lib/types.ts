export interface User { id: string; email: string; full_name: string; created_at: string }
export interface Membership { workspace_id: string; workspace_name: string; roles: string[]; permissions: string[] }
export interface Me { user: User; workspaces: Membership[] }
export interface Page<T> { items: T[]; total: number; limit: number; offset: number }

export interface Provider {
  id: string; name: string; provider: "groq" | "openrouter" | "mock"; default_model: string; key_hint: string | null;
  is_active: boolean; created_at: string; is_mock: boolean; has_key: boolean;
}
export interface Tool {
  id: string; name: string; display_name: string; description: string; config: Record<string, unknown>;
  is_enabled: boolean; risk: string;
}
export interface AgentToolRef { id: string; name: string; display_name: string }
export interface AgentConfig {
  version: number; role: string; system_instructions: string; provider_config_id: string | null;
  provider_name: string | null; model: string | null; temperature: number; max_tokens: number;
  timeout_seconds: number; max_tool_iterations: number; tools: AgentToolRef[]; created_at: string;
}
export interface Agent {
  id: string; name: string; description: string; is_active: boolean; current_version: number;
  created_at: string; updated_at: string; config: AgentConfig;
}

export interface InputField { name: string; label?: string; type: "string" | "text" | "number" | "boolean"; required: boolean; default?: unknown }
export interface DefStep {
  id: string; name: string; type: "agent" | "approval"; agent_id?: string | null; agent_version?: number | null;
  prompt?: string; retry?: { max_attempts: number; backoff_seconds: number };
  instructions?: string; content_template?: string;
}
export interface DefEdge { source: string; target: string; condition: "always" | "approved" | "rejected" }
export interface WorkflowDefinition {
  input_schema: InputField[]; steps: DefStep[]; edges: DefEdge[]; start: string; limits: { timeout_seconds?: number | null };
}
export interface WorkflowSummary {
  id: string; name: string; description: string; is_archived: boolean; created_at: string; updated_at: string;
  latest_published_version: number | null; has_draft: boolean; step_count: number;
}
export interface WorkflowVersion { id: string; version: number; status: "draft" | "published"; created_at: string; published_at: string | null }
export interface WorkflowDetail extends WorkflowSummary {
  versions: WorkflowVersion[]; draft: WorkflowDefinition | null; published: WorkflowDefinition | null;
}
export interface Schedule {
  id: string; workflow_id: string; workflow_name: string | null; name: string; cron: string; timezone: string;
  input: Record<string, unknown>; is_active: boolean; next_run_at: string | null; last_run_at: string | null; created_at: string;
}

export type RunStatus = "pending" | "queued" | "running" | "waiting_for_approval" | "completed" | "failed" | "rejected" | "cancelled";
export interface Run {
  id: string; workflow_id: string; workflow_name: string | null; workflow_version: number | null; status: RunStatus;
  trigger: string; triggered_by: string | null; triggered_by_name: string | null; uses_mock: boolean;
  current_step_id: string | null; step_count: number; retry_count: number; error: string | null;
  created_at: string; started_at: string | null; finished_at: string | null;
}
export interface TraceEntry {
  type: "llm" | "tool"; iteration?: number; content?: string; tool_calls?: string[]; prompt_tokens?: number;
  completion_tokens?: number; name?: string; arguments?: string; ok?: boolean; denied?: boolean; result?: string; duration_ms?: number;
}
export interface Attempt {
  id: string; attempt_no: number; status: string; provider: string | null; model: string | null; is_mock: boolean;
  prompt_tokens: number; completion_tokens: number; trace: TraceEntry[] | null; error: string | null;
  started_at: string; finished_at: string | null;
}
export interface StepExecution {
  id: string; step_id: string; step_name: string; step_type: "agent" | "approval"; iteration: number; status: string;
  input: Record<string, unknown> | null; output: Record<string, unknown> | null; error: string | null;
  started_at: string | null; finished_at: string | null; attempts: Attempt[];
}
export interface Approval {
  id: string; run_id: string; step_id: string; status: "pending" | "approved" | "rejected" | "cancelled"; title: string;
  instructions: string; content: string; requested_at: string; decided_at: string | null; decided_by: string | null;
  decided_by_name: string | null; comment: string | null; workflow_name: string | null;
}
export interface RunDetail extends Run {
  input: Record<string, unknown>; output: { text?: string; steps?: Record<string, string> } | null;
  steps: StepExecution[]; approvals: Approval[]; definition: WorkflowDefinition | null;
}
export interface RunEvent { id: number; type: string; step_id: string | null; message: string; data: Record<string, unknown> | null; created_at: string }
export interface AuditEntry {
  id: number; actor_user_id: string | null; actor_email: string | null; action: string; resource_type: string | null;
  resource_id: string | null; data: Record<string, unknown> | null; ip_address: string | null; created_at: string;
}
export interface Queue {
  broker_ok: boolean; queue_depth: number | null; workers: string[]; counts: Record<string, number>; items: Run[];
}
export interface Dashboard {
  counts: Record<string, number>; pending_approvals: number; agents: number; workflows: number;
  runs_by_day: { date: string; total: number; completed: number; failed: number; other: number }[]; recent_runs: Run[];
}
export interface Member { id: string; user_id: string; email: string; full_name: string; roles: string[]; created_at: string }
