# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

AI and platform engineers configuring and operating agent-based workflows. Their day-to-day work includes defining agent instructions and tool access, composing workflows, controlling human review, and understanding execution outcomes.

## Product Purpose

Cortex AgentHub lets teams configure specialized agents, compose them into workflows, run those workflows in the background, and inspect their progress and history. Success means repeatable agent work that operators can monitor, constrain, and review without losing execution state.

## Positioning

The product centers on durable, versioned multi-agent orchestration with persisted human approval checkpoints. A run can pause for a decision and resume afterward; its workflow version, step executions, events, and audit history remain inspectable.

## Operating Context

Users work in a browser-based, workspace-scoped application. Admins manage the workspace and members; designers configure agents, tools, providers, and workflows; approvers decide human-review requests; operators run and monitor workflows. Workflows can be started directly or by schedules. Providers include Groq and a deterministic Mock option for testing.

## Capabilities and Constraints

- Agent configurations are versioned; published workflows pin agent versions, and runs refer to a workflow version.
- Workflow steps include agent work and human approval, with run history, execution details, events, and audit records.
- Runs and approval state are persisted in PostgreSQL. Celery and Redis handle background execution and queueing; approval pauses release the worker and resume through a queued task.
- Access is workspace-scoped and permission-checked. The roles are admin, designer, approver, and operator.
- Agents may use only registered, enabled tools explicitly assigned to them. Network access through `http_get` is HTTPS-only and guarded by a workspace domain allowlist and request limits; arbitrary shell and SQL tools are not provided.
- Provider API keys are encrypted at rest and masked from browser responses. Mock-provider use is labelled and flagged.
- The frontend polls for live status; it does not currently use server-sent events.
- `PROJECT_STATUS.md` describes this as a feature-complete first version that is not yet production-hardened. Real Groq API use and Docker deployment are not verified there. No deployment target or formal compliance commitment has been established.

## Brand Commitments

Keep the Cortex AgentHub name and existing logo. The confirmed brand direction uses deep navy for primary elements, gold/yellow accents, white and light-gray surfaces, and dark readable typography. Future work should refine the existing product rather than replace its identity or functionality.

## Evidence on Hand

Repository documentation includes [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md), and [PROJECT_STATUS.md](PROJECT_STATUS.md). The status record reports backend tests, a live-stack smoke test, and a browser workflow through agent creation, workflow publication, execution, and approval. No customer outcomes, testimonials, third-party audits, compliance certifications, or production performance results are documented; do not invent them.

## Product Principles

- Keep human review explicit and part of workflow execution.
- Preserve run state and make execution history inspectable.
- Apply workspace permissions and explicit tool assignment to limit authority.
- Make provider and workflow versions clear so operators know what ran.
- Clearly distinguish simulated Mock output from real provider output.

## Accessibility & Inclusion

Provide keyboard-visible focus and appropriate text/control contrast. No formal conformance target or additional product-specific accessibility needs have been established.