---
name: NUTN 資工系課程理解與畢業規劃 Agent
description: 溫潤、可核對的課程規劃工作區
colors:
  primary: "#3b5694"
  primary-hover: "#2e4579"
  primary-soft: "#e7ebf4"
  background: "#f7f1e7"
  surface: "#fffbf4"
  surface-subtle: "#fbf6ec"
  text: "#2f2c27"
  text-secondary: "#5f5b54"
  border: "#e4dbcc"
  marker: "#ecd28c"
  success: "#47613f"
  warning: "#7a4c28"
  error: "#9a2f2a"
  dark-background: "#1c1d1b"
  dark-surface: "#262823"
  dark-text: "#f0ede3"
  dark-secondary: "#bfb9ab"
  dark-border: "#4a463d"
  dark-marker: "#5a4a27"
  dark-primary: "#a9badf"
  dark-action: "#52679f"
  dark-success: "#b3cba3"
  dark-warning: "#e6c08f"
  dark-error: "#eea19b"
typography:
  body:
    fontFamily: "NUTN UI TC, sans-serif"
    fontSize: "16px"
    lineHeight: 1.7
  editorial:
    fontFamily: "NUTN Editorial TC, Songti TC, PMingLiU, Georgia, serif"
    fontWeight: 600
rounded:
  sm: "12px"
  md: "16px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#fffbf4"
    rounded: "{rounded.sm}"
    padding: "7px 20px"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.sm}"
    padding: "7px 20px"
---

# Design System: NUTN 修課規劃

<!-- impeccable:design-map -->
Name: NUTN 資工系課程理解與畢業規劃 Agent
Colors: primary: primary #3b5694; neutral: background #f7f1e7; primary: dark-primary #a9badf; neutral: surface #fffbf4; neutral: dark-background #1c1d1b
Fonts: NUTN UI TC (body); NUTN Editorial TC (editorial)
Radius: sm 12px, md 16px
Map: frontend/src/styles/tokens.css
Map: frontend/public/fonts/README.md
Full: .impeccable/design-full.md (read a section when you need its detail)

## Notebook marks (kept on purpose, used sparingly)

- Marker highlight: only on the one page title (`.page-identity h1`).
- Pencil underline: only under section headings and on link hover. Never pair it with a straight rule.
- Shapes stay plain: cards, buttons and the Agent panel use `--radius-sm` / `--radius-md`, no hand-drawn frames or uneven radii.
- Buttons: filled `--action` for the one main action in a step; everything else is a quiet hairline or text button.
- Surfaces: one `--surface` tint for cards on the `--paper` page; no second tint for side-by-side cards.

## Color roles

Every color answers one question; nothing is decorative.

| Role | Tokens | Used for |
| --- | --- | --- |
| Paper and graphite | `--paper`, `--surface`, `--surface-subtle`, `--ink`, `--muted`, `--rule`, `--pencil*` | Page, cards, text, hairlines. Roughly 90% of the screen. |
| Blue ink | `--action`, `--accent`, `--accent-soft` | The one main action per step, links, focus rings, the current nav item. No other blue. |
| Highlighter | `--notebook-marker` | Only behind the page title. Amber in both themes; dark is dimmed, not inverted. |
| Status | `--success`, `--warning`, `--query-error` (+ `-soft`) | Only for a state the student must read: met, needs checking, failed. Never as decoration. |

Dark mode is its own palette, not an inversion: text and links get lighter, but the filled action stays a dim blue (`#52679f`) so it does not glow. Contrast pairs are checked to WCAG AA.

## Icons

Keyline Icons, rounded stroke set (MIT), stored as path strings in `frontend/src/icons.ts`. Render with `<svg viewBox="0 0 24 24"><path :d="icons.x" /></svg>`; the global `svg` rule supplies `currentColor`, 20px and a 1.75 stroke. Do not set stroke widths per component. Only the Gemini mark is drawn separately.

## Components

ui-sdk (`@ui-sdk/vue`) is the only component layer: it supplies behavior, focus and ARIA, and this app supplies every style. No second UI library. Looks live in `frontend/src/styles/app.css`; components add only layout (margin, width, alignment).

| Need | Use | Rule |
| --- | --- | --- |
| Main action of a step | `<Button data-variant="primary">` | One per step. Form submits are labelled too; nothing turns primary by position. |
| Any other action | `<Button data-variant="secondary">` | Hairline border, accent tint on hover. |
| Low-emphasis action in dense content | `<Button data-variant="quiet">` | Accent text, underline on hover. |
| Action with meaning | add `data-tone="warning"` or `data-tone="danger"` | Colors border and text only; never fills. |
| Link that acts as a button | `<RouterLink data-variant="primary">` | Same box as a button; no pencil underline. |
| Show more / hide | native `<details><summary>` | Shared chevron, spacing, hover and focus. A panel that draws its own marker must be added to the exclusion list in `app.css`. |
| Dialog, file input, accordion, field | the matching ui-sdk part | Style through `data-slot`, never by re-implementing behavior. |

Variant rules carry `:not(#v)` so they win over component rules such as `.panel button`; restyle a variant here, not in a component.

## uispace finish

`@uispace/theme` (MIT, pinned 0.3.0) gives ui-sdk parts a lit top edge, warm shadows and spring motion. `frontend/src/styles/uispace.css` imports only tokens, controls, surfaces, motion and focus, inside uispace's cascade layers, and maps its `--ui-*` / `--us-*` tokens onto the palette above; unlayered app CSS always wins. Spring durations are set 15% shorter in `uispace.css` (snappy 360ms, gentle 473ms), with their own reduced-motion reset to 0ms. Dialogs, menus and selects take their entrance from uispace only — do not add a second keyframe on them. Developer-only switches live in the 設定 menu (`SettingsMenu.vue`), not the top bar.
