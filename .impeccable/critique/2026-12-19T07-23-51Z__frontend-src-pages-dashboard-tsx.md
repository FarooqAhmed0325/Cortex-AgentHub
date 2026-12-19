---
target: authenticated dashboard
total_score: 24
max_score: 40
na_heuristics:
p0_count: 0
p1_count: 2
target_identity: "file:D:\\DPO\\cortex-agenthub-complete\\cortex-agenthub\\frontend\\src\\pages\\Dashboard.tsx"
target_fingerprint: "sha256:516e45bb9cff407b414f02b7d638cf965f9804dad6bdea60ac946f0b8cfc3e4d"
target_path: "D:\\DPO\\cortex-agenthub-complete\\cortex-agenthub\\frontend\\src\\pages\\Dashboard.tsx"
timestamp: 2026-12-19T07-23-51Z
slug: frontend-src-pages-dashboard-tsx
---
⚠️ DEGRADED: single-context (Assessment B tools unavailable to Explore; parent completed B after A finished; Assessment A was independently delegated)

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|---|---:|---|
| 1 | Visibility of System Status | 2/4 | Five-second polling has no visible freshness or update state. |
| 2 | Match System / Real World | 3/4 | Core run language is familiar, but “In progress” hides which states are included. |
| 3 | User Control and Freedom | 3/4 | Navigation and retry are available; the dashboard offers limited filtering or dismissal. |
| 4 | Consistency and Standards | 3/4 | Shared primitives are coherent, but dashboard links use indigo against the documented navy/gold system. |
| 5 | Error Prevention | 2/4 | Pending, queued, and running runs are combined into one metric. |
| 6 | Recognition Rather Than Recall | 3/4 | Text labels help, though users must infer the aggregate count’s meaning. |
| 7 | Flexibility and Efficiency of Use | 2/4 | The run CTA leads to the workflow list; no dashboard-level triage or filter path is present. |
| 8 | Aesthetic and Minimalist Design | 3/4 | The page is restrained, but metric, chart, workspace, and recent-run sections compete for emphasis. |
| 9 | Help Users Recover from Errors | 2/4 | Shared retry exists, but the error heading is generic and recovery context is limited. |
| 10 | Help and Documentation | 1/4 | First-use guidance is conditional; metrics and chart interpretation lack contextual help. |
| **Total** |  | **24/40** | **Acceptable; operational clarity needs work.** |

### Cognitive Load

**1 of 8 checklist items failed: Single focus.** The launch action, four summary metrics, chart, workspace totals, and recent runs compete without making monitoring and triage clearly primary. Chunking, grouping, basic hierarchy, one-decision-at-a-time, choice count, working-memory demand, and progressive disclosure pass on source review. No decision point presents more than four visible options.

## Design Specificity Verdict

**Moderately product-specific.** The approval alert, Mock marker, versioned run links, and status vocabulary reflect Cortex AgentHub’s orchestration and review model. The palette and restrained styling align with the “Control Desk” system in [PRODUCT.md](PRODUCT.md) and [DESIGN.md](DESIGN.md). The four-stat/chart/workspace/recent-table composition remains category-standard and does not yet foreground durable, reviewable execution.

**Deterministic scan:** `impeccable detect --json frontend/src/pages/Dashboard.tsx` returned one warning: `ai-color-palette`, at [Dashboard.tsx](frontend/src/pages/Dashboard.tsx#L111), for `text-indigo-600` on a dashboard link. This agrees with the source review’s palette-consistency issue. No other findings were returned.

**Browser evidence:** A fresh tab opened `http://127.0.0.1:5173/`, but the application redirected to `/login`; its `/api/v1/auth/refresh` request returned 502. The authenticated dashboard could not be visually inspected. No detector overlay was injected or shown. No credentials were entered. Assessment A was source-based; Assessment B was completed in the parent context because the Explore subagent lacked terminal/browser tools.

## Overall Impression

The dashboard is calm and understandable, but it reads more like a general activity overview than an operations console: state ambiguity and missing failure context slow the main job of deciding what needs attention.

## What’s Working

- Approval-needed work receives an explicit alert with a direct route to Approvals.
- Recent runs retain workflow version and explicitly mark Mock runs, supporting traceability.
- The chart provides day-level accessible labels and keyboard focus; shared loading and error states include status and retry affordances.

## Priority Issues

- **[P1] “In progress” merges distinct run states.** `Dashboard.tsx` adds pending, queued, and running into one figure while showing awaiting approval separately. This makes the headline count harder to interpret during triage. **Fix:** separate queued/pending from active execution and awaiting approval, with explicit labels. **Suggested command:** `/impeccable clarify`.
- **[P1] Failed runs lack dashboard-level triage context.** The failure tile is only a count, while the recent-run table shows workflow, status, and start time. Operators must open runs individually to learn what needs attention. **Fix:** provide a focused needs-attention list with workflow, failure/approval state, and direct inspection. **Suggested command:** `/impeccable layout`.
- **[P2] Polling has no visible freshness cue.** Dashboard data refetches every five seconds, but users cannot see when it last updated or whether it is stale. **Fix:** show a compact update time and clear stale/error state. **Suggested command:** `/impeccable polish`.
- **[P2] The primary action’s label overpromises.** “Run a workflow” links to `/workflows`, not a run-start flow. **Fix:** route to workflow selection/start or rename the action “Browse workflows.” **Suggested command:** `/impeccable clarify`.
- **[P2] Dashboard links drift from the committed palette.** The detector flags `text-indigo-600`, which conflicts with the documented navy/gold link emphasis. **Fix:** use the established navy link role and reserve gold for active navigation/review emphasis. **Suggested command:** `/impeccable colorize`.

## Persona Red Flags

- **Alex, power user:** The top action is easy to find but opens the workflow catalog rather than a direct run-start path. Failures are not triageable from the summary, so inspection becomes a sequence of individual run opens. No dashboard shortcut or batch path is evident.
- **Sam, keyboard/screen-reader user:** The chart provides per-day labels and focus styling, and statuses are text-labeled. Polled metric changes are not announced as live updates, so Sam may not know the dashboard has changed without revisiting its content.

## Minor Observations

- The chart has no numeric y-axis; labels and hover details help, but bar comparison depends on estimating height.
- The final “Publish it and run it” onboarding instruction is plain text rather than an actionable link.
- The dashboard’s status count semantics deserve a short inline explanation if the labels must remain aggregated.

## Questions to Consider

- Should the dashboard lead with live-run triage, launching workflows, or workspace health?
- Should “Run a workflow” start the run flow directly, or should it say “Browse workflows”?
- Which gap matters most first: state separation, failure details, or data freshness?
