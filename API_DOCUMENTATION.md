# Cortex AgentHub - API documentation

Interactive docs (Swagger UI) are served by the running backend at `/api/docs`; the machine-readable schema is at `/api/openapi.json`.
This table is generated from that schema (52 operations). All paths are under `/api/v1`.

## Conventions
- **Auth:** `Authorization: Bearer <access token>` (15 min). Obtain via `POST /auth/login` or `/auth/register`. A refresh token is set as an httpOnly cookie (path `/api/v1/auth`); `POST /auth/refresh` rotates it. Re-using an old refresh token revokes the whole token family.
- **Workspace:** every workspace-scoped endpoint requires `X-Workspace-Id: <workspace id>`; the caller must be a member. Cross-workspace access returns 404/403.
- **Authorization:** role -> permission matrix in `backend/app/core/constants.py` (admin, designer, approver, operator), enforced server-side per endpoint.
- **Errors:** JSON `{"error": {"code", "message", ...}}`; validation failures are 422, duplicate approval decisions 409, rate limits 429.
- **Pagination:** list endpoints that return pages use `limit`/`offset` and respond `{items,total,limit,offset}`.
- **Secrets:** provider API keys are write-only; responses contain only a masked hint (`••••1234`).

## Endpoints
| Method | Path | Summary |
|---|---|---|
| GET | `/api/v1/agents` | List Agents |
| POST | `/api/v1/agents` | Create Agent |
| GET | `/api/v1/agents/{agent_id}` | Get Agent |
| PATCH | `/api/v1/agents/{agent_id}` | Update Agent |
| DELETE | `/api/v1/agents/{agent_id}` | Delete Agent |
| GET | `/api/v1/agents/{agent_id}/versions` | Agent Versions |
| GET | `/api/v1/approvals` | List Approvals |
| GET | `/api/v1/approvals/{approval_id}` | Get Approval |
| POST | `/api/v1/approvals/{approval_id}/decision` | Decide Approval |
| GET | `/api/v1/audit-logs` | Audit Logs |
| POST | `/api/v1/auth/change-password` | Change Password |
| POST | `/api/v1/auth/login` | Login |
| POST | `/api/v1/auth/logout` | Logout |
| GET | `/api/v1/auth/me` | Me |
| PATCH | `/api/v1/auth/me` | Update Me |
| POST | `/api/v1/auth/refresh` | Refresh |
| POST | `/api/v1/auth/register` | Register |
| GET | `/api/v1/dashboard` | Dashboard |
| GET | `/api/v1/health` | Health |
| GET | `/api/v1/llm-providers` | List Providers |
| POST | `/api/v1/llm-providers` | Create Provider |
| GET | `/api/v1/llm-providers/catalog` | Provider Catalog |
| PATCH | `/api/v1/llm-providers/{provider_id}` | Update Provider |
| DELETE | `/api/v1/llm-providers/{provider_id}` | Delete Provider |
| POST | `/api/v1/llm-providers/{provider_id}/test` | Test Provider |
| GET | `/api/v1/members` | List Members |
| POST | `/api/v1/members` | Add Member |
| PATCH | `/api/v1/members/{member_id}` | Update Member |
| DELETE | `/api/v1/members/{member_id}` | Remove Member |
| GET | `/api/v1/schedules` | List Schedules |
| POST | `/api/v1/schedules` | Create Schedule |
| PATCH | `/api/v1/schedules/{schedule_id}` | Update Schedule |
| DELETE | `/api/v1/schedules/{schedule_id}` | Delete Schedule |
| GET | `/api/v1/task-queue` | Task Queue |
| GET | `/api/v1/tools` | List Tools |
| PATCH | `/api/v1/tools/{tool_id}` | Update Tool |
| GET | `/api/v1/workflow-runs` | List Runs |
| GET | `/api/v1/workflow-runs/{run_id}` | Get Run |
| POST | `/api/v1/workflow-runs/{run_id}/cancel` | Cancel Run |
| GET | `/api/v1/workflow-runs/{run_id}/events` | Run Events |
| POST | `/api/v1/workflow-runs/{run_id}/retry` | Retry Run |
| GET | `/api/v1/workflows` | List Workflows |
| POST | `/api/v1/workflows` | Create Workflow |
| POST | `/api/v1/workflows/validate` | Validate Workflow |
| GET | `/api/v1/workflows/{workflow_id}` | Get Workflow |
| DELETE | `/api/v1/workflows/{workflow_id}` | Archive Workflow |
| PUT | `/api/v1/workflows/{workflow_id}/draft` | Save Draft |
| POST | `/api/v1/workflows/{workflow_id}/publish` | Publish Workflow |
| POST | `/api/v1/workflows/{workflow_id}/run` | Run Workflow |
| GET | `/api/v1/workspace` | Current Workspace |
| PATCH | `/api/v1/workspace` | Update Workspace |
| POST | `/api/v1/workspaces` | Create Workspace |

## Key flows
1. `POST /auth/register` -> token + first workspace.
2. `POST /llm-providers` (Groq key, or use the pre-created Mock provider) -> `POST /agents` -> `POST /workflows` (definition JSON) -> `POST /workflows/{id}/publish`.
3. `POST /workflows/{id}/run` returns **202** immediately; poll `GET /workflow-runs/{id}` (and `/events`).
4. When status is `waiting_for_approval`, `POST /approvals/{id}/decision` with `{"decision": "approve"|"reject", "comment": "..."}` (comment required for reject in the UI).
5. A `failed` run can be continued with `POST /workflow-runs/{id}/retry`; any active run can be stopped with `/cancel`.
