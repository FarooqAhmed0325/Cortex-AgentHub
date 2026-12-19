---
name: Cortex AgentHub
description: Existing visual system for workspace-scoped agent orchestration.
colors:
  cortex-navy: "#102a43"
  cortex-navy-hover: "#173c5b"
  navy-ink: "#183b56"
  muted-gold: "#d49b1d"
  active-gold: "#a66c00"
  gold-wash: "#fff7e2"
  logo-charcoal: "#111827"
  logo-gold: "#f59e0b"
  cool-cloud: "#f4f6f8"
  surface-white: "#ffffff"
  text-primary: "#1e293b"
  text-strong: "oklch(0.208 0.042 265.755)"
  text-secondary: "oklch(0.446 0.043 257.281)"
  text-muted: "oklch(0.554 0.046 257.417)"
  neutral-soft: "oklch(0.984 0.003 247.858)"
  neutral-subtle: "oklch(0.968 0.007 247.896)"
  border-soft: "oklch(0.929 0.013 255.508)"
  focus-blue: "#315f87"
  status-running-bg: "#eef3f7"
  status-running-text: "#183b56"
  status-queued-bg: "oklch(0.977 0.013 236.62)"
  status-queued-text: "oklch(0.5 0.134 242.749)"
  status-complete-bg: "oklch(0.979 0.021 166.113)"
  status-complete-text: "oklch(0.508 0.118 165.612)"
  status-failed-bg: "oklch(0.971 0.013 17.38)"
  status-failed-text: "oklch(0.505 0.213 27.518)"
  status-review-bg: "oklch(0.987 0.022 95.277)"
  status-review-text: "oklch(0.473 0.137 46.201)"
rounded:
  control: "6px"
  utility: "8px"
  auth-frame: "16px"
  full: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  2xl: "24px"
  3xl: "32px"
typography:
  body:
    fontFamily: '"Segoe UI", ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: "16px"
    fontWeight: 400
    lineHeight: "24px"
  title:
    fontFamily: '"Segoe UI", ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: "24px"
    fontWeight: 500
    lineHeight: "32px"
    letterSpacing: "-0.025em"
  action:
    fontFamily: '"Segoe UI", ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: "14px"
    fontWeight: 500
    lineHeight: "20px"
  label:
    fontFamily: '"Segoe UI", ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: "12px"
    fontWeight: 500
    lineHeight: "16px"
components:
  button-primary:
    backgroundColor: "{colors.cortex-navy}"
    textColor: "{colors.surface-white}"
    typography: "{typography.action}"
    rounded: "{rounded.control}"
    padding: "8px 16px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.cortex-navy-hover}"
  card:
    backgroundColor: "{colors.surface-white}"
    rounded: "{rounded.control}"
    padding: "16px"
  input:
    backgroundColor: "{colors.surface-white}"
    textColor: "{colors.text-strong}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
    height: "40px"
  navigation-active:
    backgroundColor: "{colors.gold-wash}"
    textColor: "{colors.cortex-navy}"
    rounded: "{rounded.control}"
    padding: "8px 10px"
---

# Design System: Cortex AgentHub

## Overview

**Creative North Star: "The Control Desk"**

Cortex AgentHub presents agent configuration and execution as operational work that should stay legible and accountable. The interface is precise, calm, and quietly utilitarian, with a compact hierarchy suited to repeated use rather than a promotional or editorial experience.

Cool, light work surfaces establish the field; Cortex navy marks decisive actions, while muted gold identifies the active location and review-related emphasis. The existing logo at [frontend/public/favicon.svg](frontend/public/favicon.svg) and sign-in illustration remain brand assets. Avoid glossy gradients, glass effects, glow, and decorative treatment that competes with workflow state.

**Key Characteristics:**
- A cool-cloud canvas with white working surfaces.
- Navy actions and restrained gold navigation accents.
- Compact, readable controls and semantically colored status states.
- Flat-at-rest surfaces with elevation reserved for interaction and overlays.

## Colors

The palette pairs Cortex navy and muted gold with cool neutrals; operational status colors carry distinct meanings rather than decoration.

### Primary
- **Cortex Navy** (#102a43): Primary actions, active navigation text, and enabled switches.
- **Navy Ink** (#183b56): Secondary navy text and running-state emphasis.
- **Logo Charcoal** (#111827): Dark sign-in illustration surface and existing logo field.

### Secondary
- **Muted Gold** (#d49b1d): Active-navigation marker and restrained brand accent.
- **Active Gold** (#a66c00): Active navigation icon.
- **Gold Wash** (#fff7e2): Active navigation background.
- **Logo Gold** (#f59e0b): Existing mark detail; retain the asset rather than recreating it with UI text.

### Tertiary
- **Queued Sky** (oklch(0.977 0.013 236.62) / oklch(0.5 0.134 242.749)): Queued state background and text.
- **Completed Emerald** (oklch(0.979 0.021 166.113) / oklch(0.508 0.118 165.612)): Successful and completed states.
- **Failed Red** (oklch(0.971 0.013 17.38) / oklch(0.505 0.213 27.518)): Failed and rejected states.
- **Review Amber** (oklch(0.987 0.022 95.277) / oklch(0.473 0.137 46.201)): Approval-needed and draft states.
- **Running Navy** (#eef3f7 / #183b56): Running state.

### Neutral
- **Cool Cloud** (#f4f6f8): Main application canvas.
- **White** (#ffffff): Cards, forms, and primary text-on-navy.
- **Primary Text** (#1e293b): Root text color.
- **Strong Text** (oklch(0.208 0.042 265.755)): Headings and key values.
- **Secondary Text** (oklch(0.446 0.043 257.281)): Supporting copy and table content.
- **Muted Text** (oklch(0.554 0.046 257.417)): Labels, hints, and metadata.
- **Soft Neutral** (oklch(0.984 0.003 247.858)): Subtle surface fill.
- **Subtle Neutral** (oklch(0.968 0.007 247.896)): Quiet control and badge fill.
- **Soft Border** (oklch(0.929 0.013 255.508)): Card and divider border.
- **Focus Blue** (#315f87): Keyboard focus outline and form focus ring.

**The State Meaning Rule.** Keep green for completion, red for failure/rejection, amber for review/draft, slate for pending/cancelled, navy for running, and sky for queued work.

## Typography

**Display Font:** No separate display face; use the application stack beginning with Segoe UI.
**Body Font:** "Segoe UI", ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, sans-serif.
**Label/Mono Font:** The body stack for labels; monospace is reserved for technical identifiers and code.

**Character:** Neutral sans-serif typography keeps operational data familiar and scannable. Weight and size shifts provide hierarchy; there is no decorative display treatment.

### Hierarchy
- **Title** (500, 24px, 32px line height): Page headings use tight tracking; the authentication heading is 24px with a 30px line height.
- **Body** (400, 16px, 24px): Root reading size; most dense application copy uses 14px with 20px line height.
- **Action** (500, 14px, 20px): Buttons, navigation, and form labels.
- **Label** (500, 12px, 16px): Metadata, hints, and compact table headings.
- **Metric** (500, 28px, 28px): Dashboard statistic values, with tabular numerals.

## Layout

The authenticated workspace uses a centered content region up to 1280px wide, with 16px horizontal gutters on narrow screens and 24px from the `sm` breakpoint. The fixed 256px sidebar appears from `lg` upward; smaller screens use a dismissible navigation drawer. The top bar is 64px high. Page content begins with 20px vertical padding, increasing to 24px at `sm`.

Use the existing 4px-based Tailwind spacing rhythm, commonly 8, 12, 16, 20, and 24px. Content grids typically move to two columns at `md` and wider working layouts at `lg`. Agent rows reflow their controls on tablet and stack on narrow phones. Tables retain their column structure inside a horizontally scrollable region when needed. The sign-in frame uses a two-column form/illustration layout and stacks below 768px.

## Elevation & Depth

The workspace is flat at rest: borders and tonal differences do most of the separation, with only a very low card shadow. Hovered statistics gain a soft, short shadow; dialogs and the sign-in frame use stronger depth to distinguish overlays or contain the authentication flow. Shadows are ambient and contextual, not a default glow around controls.

### Shadow Vocabulary
- **Surface Rest** (`0 1px 2px rgba(15,23,42,0.035)`): White card at rest.
- **Surface Hover** (`0 4px 12px rgba(15,23,42,0.055)`): Hovered dashboard statistic.
- **Auth Frame** (`0 16px 40px rgba(15,23,42,0.08)`): Sign-in/register frame against the page canvas.
- **Input Focus** (`0 0 0 3px rgba(49,95,135,0.14)`): Focused authentication input.

**The Flat-at-Rest Rule.** Keep working surfaces quiet; reserve visible elevation for a state change, modal, or authentication frame.

## Shapes

Shared cards, buttons, inputs, navigation links, and badges use 6px corners. Alerts and toast surfaces use 8px corners; the sign-in frame is a 16px exception. Switches and avatars are fully rounded. Borders are thin and low-contrast, with no heavy outlines at rest; focus remains clearly visible.

## Components

### Buttons
- **Character:** Quietly utilitarian, with a clear primary action.
- **Shape:** 6px corners; 40px minimum height.
- **Primary:** Cortex navy with white text, 14px medium, and 8px by 16px padding.
- **Hover / Focus:** Primary shifts to #173c5b; keyboard focus uses a 2px outline with offset.
- **Secondary / Ghost / Danger:** Secondary is white with a subtle ring; ghost remains text-led; danger uses red. Loading disables the control and displays a spinner.

### Chips
- **Character:** Small, state-first labels that stay secondary to the workflow name or action.
- **Style:** Compact 12px text, 6px corners, semantic tinted background and inset ring.
- **State:** Status labels preserve the status mapping above; live queued/running states include a small indicator. The Mock label remains explicit and neutral.

### Cards / Containers
- **Character:** Quiet working surfaces with a clear boundary and almost no resting elevation.
- **Corner Style:** 6px for shared cards.
- **Background:** White against the cool-cloud page canvas.
- **Shadow Strategy:** Minimal at rest; use the surface-hover treatment only where the component already has an interactive hover state.
- **Border:** Thin soft-neutral border.
- **Internal Padding:** Commonly 16px or 20px, depending on content density.

### Inputs / Fields
- **Character:** Direct, readable controls with focus made explicit rather than decorative.
- **Style:** Full-width white controls, 40px minimum height, 6px corners, and a light slate ring/border.
- **Focus:** Focus blue ring; the authentication form strengthens this to a 3px translucent ring.
- **Error / Disabled:** Errors use red text and alert styling; disabled controls use a muted neutral surface and text.

### Navigation
- **Character:** Compact section navigation that makes location and permissions easy to scan.
- **Style:** 14px medium labels with 18px Lucide icons and consistent 12px icon gaps.
- **Default / Hover:** Muted slate text; hover uses a light neutral surface.
- **Active:** Gold-wash background, navy text, gold icon, and a 3px gold marker.
- **Mobile:** The sidebar becomes an overlay drawer with a dimmed backdrop and a 40px close control.

### Workflow Steps
**Character:** A linear, inspectable sequence with agent work and human review visibly distinct.

Agent and human-approval steps use distinct navy and amber icon tiles and labels; a thin type-colored edge and connector line reinforce sequence without replacing the text labels.

### Agent Identity Mark
**Character:** A compact roster anchor, not a decorative illustration.

The agent list uses a 40px square slate tile with a 10px corner, soft border, and navy icon. Keep this identity mark within agent-related contexts.

## Do's and Don'ts

### Do:
- **Do** use the existing favicon mark and keep the Cortex navy, muted gold, and cool-neutral roles intact.
- **Do** keep status colors semantically consistent across dashboard, run history, approvals, and workflow detail.
- **Do** preserve visible keyboard focus and the existing reduced-motion handling.
- **Do** use the shared button, card, field, badge, dialog, and table primitives for common patterns.
- **Do** keep the authentication illustration specific to the authentication surface rather than repeating it across operational pages.

### Don't:
- **Don't** add purple or blue gradient backdrops, glossy glass effects, or glow treatments.
- **Don't** use gold as a substitute for completion/failure colors or remove the explicit Mock label.
- **Don't** add oversized headings, nested card scaffolds, or decorative motion to routine page transitions.
- **Don't** apply the 16px authentication-frame radius to the shared operational cards and controls.