# PymePilot AI Design System

## 0. Research Log

- Embedded references: shortlist `airtable.md` (spreadsheet CRM), `shopify.md` (retail operations) and `intercom.md` (customer records); picked frontend `taste-skill.md` plus Airtable's structured data language because this is an internal commercial CRM, not a marketing surface. The product does not use Airtable's logo or brand copy.
- UI/UX Pro Max: query `bicycle distributor inventory procurement admin CRM dashboard` recommended a data-dense dashboard and paired light/dark themes. The suggested landing-page pattern was not used because this is an application shell.
- Charts: query `commercial orders revenue margin product comparison time series` recommended line charts for time series and horizontal bars for category comparisons, with value labels and a table alternative.
- Lazyweb: skipped because the documented lane requires issuing an anonymous remote research token. That external write was not authorized; no Lazyweb screenshots were fetched or viewed.
- StyleGallery: retrieved `fixed-sidenav-shell` and chose it for stable administration navigation with a scrolling main region: https://github.com/changeroa/StyleGallery/blob/main/patterns/viewport-shell/fixed-sidenav-shell.md.
- Imagen drafts: skipped; no image-generation tool is available in this session and the admin CRM has no need for decorative imagery.

## 1. Atmosphere & Identity

A calm, operational workspace for a small bicycle distributor. It prioritizes the commercial decision and its source, keeps dense records readable, and makes public versus internal information distinct through access and content rather than decoration. The signature is a precise blue action color on a neutral, tabular workspace.

Design read: administrative CRM for a Colombian bicycle distributor, for an owner or sales operator, with a clear and restrained B2B language based on a spreadsheet-style data workspace. Design variance 3/10, motion intensity 1/10, visual density 5/10. This is an internal tool, not a consumer storefront.

## 2. Color

### Palette

| Role | Token | Light | Dark | Usage |
|---|---|---|---|---|
| Surface / primary | `--surface-primary` | `#FFFFFF` | `#111820` | Main page |
| Surface / secondary | `--surface-secondary` | `#F4F6F8` | `#1B252F` | Sidebar, table header, grouped controls |
| Surface / elevated | `--surface-elevated` | `#FFFFFF` | `#222E39` | Dialog or focused detail region |
| Text / primary | `--text-primary` | `#181D26` | `#F3F6F8` | Main labels and values |
| Text / secondary | `--text-secondary` | `#43505D` | `#C0CAD3` | Context and descriptions |
| Text / tertiary | `--text-tertiary` | `#5E6974` | `#A4B0BA` | Metadata; never required instructions |
| Border / default | `--border-default` | `#D7DEE5` | `#3B4854` | Neutral control outlines and table rules |
| Border / subtle | `--border-subtle` | `#E8EDF1` | `#2C3944` | Secondary separators |
| Accent / primary | `--accent-primary` | `#1B61C9` | `#1B61C9` | Primary action and keyboard focus |
| Accent / link | `--accent-link` | `#1B61C9` | `#78A9F5` | Text links |
| Accent / on-primary | `--accent-on-primary` | `#FFFFFF` | `#FFFFFF` | Text on primary action |
| Status / success | `--status-success` | `#176B45` | `#70D2A0` | Confirmed / delivered with a label |
| Status / warning | `--status-warning` | `#8A5200` | `#F2C36B` | Expiring / needs attention with a label |
| Status / error | `--status-error` | `#A52424` | `#FF9292` | Failed / invalid with a label |
| Status / info | `--status-info` | `#1B61C9` | `#78A9F5` | Informational state |

### Rules

- Blue is the one action accent. Green, amber and red are reserved for semantic status and always appear with text.
- The primary action stays `#1B61C9` in both themes so Streamlit's native white button text remains legible; dark-theme links use the lighter `--accent-link` token.
- Keep all surfaces in one light or dark theme; use semantic Streamlit theme variables so theme selection does not require duplicated page markup.
- Never expose supplier or financial privacy by a color treatment. Authorization and allowlists decide which data exists in the public response.
- Palette inspiration: Airtable's navy/blue structured-data reference. These project tokens are adapted and do not reproduce its logo or proprietary assets.

## 3. Typography

| Level | Size | Weight | Line height | Usage |
|---|---:|---:|---:|---|
| Display | 40 px | 700 | 1.15 | Page title only when a screen needs it |
| H1 | 32 px | 700 | 1.2 | Main section |
| H2 | 25 px | 650 | 1.3 | Subsection |
| H3 | 20 px | 600 | 1.4 | Detail group |
| Body large | 18 px | 400 | 1.55 | Primary explanation |
| Body | 16 px | 400 | 1.55 | General content |
| Body small | 14 px | 400 | 1.45 | Secondary help |
| Caption | 12 px | 500 | 1.4 | Nonessential metadata |

- Primary family: system sans (`system-ui`, platform sans-serif fallback). Do not fetch remote fonts.
- Numeric values, aligned money and tabular data use tabular numerals.
- Body text is at least 14 px. Spanish labels use sentence case and Colombian currency formatting only when the record declares COP.
- Heading steps are at least 1.25x; body labels also differ by weight or semantic color.

## 4. Spacing & Layout

Base unit: 4 px. Tokens: `--space-1` 4 px, `--space-2` 8 px, `--space-3` 12 px, `--space-4` 16 px, `--space-6` 24 px, `--space-8` 32 px, `--space-12` 48 px.

- Desktop content is capped at 1440 px. Main content has a 24 px gutter at roomy widths and 16 px at phone widths.
- Breakpoints: 390 px phone capture, 768 px compact/tablet, 1024 px wide application shell, 1440 px desktop, 1920 px page stress.
- CRM navigation is persistent at desktop and collapses through Streamlit's sidebar on narrow screens. Main content remains first in reading order after navigation.
- Dense tables show a small set of decision columns on phone and move secondary values to a detail view; primary content must not require horizontal scrolling.
- Layout: CRM shell - keep administration navigation stable while content views scroll -> fixed-sidenav-shell (https://github.com/changeroa/StyleGallery/blob/main/patterns/viewport-shell/fixed-sidenav-shell.md); scroll owner: Streamlit main document (`stMain`); anti-patterns: nested primary scrollbars, clipped tables and fixed controls covering content.
- Layout: Dashboard - compare grounded indicators and trends -> intrinsic grid with stacked single-column fallback; scroll owner: Streamlit main document (`stMain`); anti-patterns: fake metrics, equal decorative cards and horizontal page overflow.
- Layout: Proveedores - scan records, filter and inspect one supplier -> fixed-sidenav-shell + record table/detail; scroll owner: Streamlit main document (`stMain`); anti-patterns: nested table scroll, hidden supplier status and unconfirmed writes.
- Layout: Cotizaciones y pedidos - compare records and inspect one selected record -> fixed-sidenav-shell + record table/detail; scroll owner: Streamlit main document (`stMain`); anti-patterns: horizontal page overflow, private values in public documents and status changes without preview.
- Layout: Estadisticas - compare values over a selected period -> fixed-sidenav-shell + intrinsic chart/table stack; scroll owner: Streamlit main document (`stMain`); anti-patterns: chart without units/source, chart as the only data representation and invented aggregates.
- Layout: Asistente - follow the conversation and open grounding evidence -> fixed-sidenav-shell + one document-scrolling conversation; scroll owner: Streamlit main document (`stMain`); anti-patterns: nested primary chat scroll, unsanitized raw data and an unlabelled JSON dump.

## 5. Components

### Application shell

- **Structure:** Streamlit page title, navigation sidebar, one main content region, in-page feedback beside the request/action.
- **Variants:** desktop sidebar, collapsed phone sidebar.
- **Spacing:** page gutter and section tokens from Section 4.
- **States:** signed out, loading route, ready, service unavailable, empty result.
- **Accessibility:** visible title, natural document order, keyboard reachable navigation, focus remains visible.
- **Motion:** no entrance animation; native sidebar interaction only.
- **Layout:** fixed-sidenav-shell; main document owns page scroll.

### Summary metrics

- **Structure:** label, sourced value and period/definition, grouped in a compact row.
- **Variants:** quote value, confirmed orders, delivered value, estimated margin, conversion rate.
- **Spacing:** one compact group; at least twice that gap between groups.
- **States:** unknown while loading, empty period, loaded, failed read.
- **Accessibility:** unit and period are textual; no metric appears with invented data.
- **Motion:** values update without count-up animation.
- **Layout:** intrinsic grid; one column on phone.

### Record table and detail

- **Structure:** visible title, labeled filters, sortable data, row details, pagination when needed.
- **Variants:** providers/offers, quotes, orders, evidence.
- **Spacing:** row content uses compact spacing; group separation uses `--space-6` or greater.
- **States:** loading, no records, loaded, error with retry, stale data marked as such.
- **Accessibility:** visible labels, headers and sort state; statuses have words as well as color; provide an alternative detail view on narrow screens.
- **Motion:** none beyond the control's pressed/focus feedback.
- **Layout:** main content scrolls; avoid nested same-axis scrolling.

### Confirmed-write form

- **Structure:** labeled fields, summary of exact operation, explicit confirmation control, submit and result beside the target record.
- **Variants:** supplier/offer edit, order status transition.
- **Spacing:** field group 16 px; separate summary and action by 24 px.
- **States:** editable, validation failure, confirmation required, sending, success, conflict, uncertain outcome, service error.
- **Accessibility:** no write occurs unless the explicit confirmation is checked; keyboard focus never defaults to the confirmation or destructive action; preserve inputs on failure.
- **Motion:** native disabled/loading state only.
- **Layout:** labels above controls; fields stack on phone.

### Assistant and evidence panel

- **Structure:** session selector, chat history, labeled prompt input, response, execution status and an expander containing sanitized raw JSON/evidence.
- **Variants:** empty conversation, loaded history, response with evidence, insufficient data, failed request.
- **Spacing:** conversation messages grouped by role; evidence separated from response text.
- **States:** empty, submitting, answered, tool error, backend unavailable, new session.
- **Accessibility:** role and text identify each message; raw JSON is selectable and labeled; long values wrap.
- **Motion:** no generated typing animation; loading feedback appears in place.
- **Layout:** one document scroll owner; the evidence expander does not become a second primary scroll region.

### Charts

- **Structure:** title, date range and unit, plot, short textual summary and equivalent data table.
- **Variants:** line for values over time, horizontal bar for ranked products/providers, distribution only when categories are few.
- **Spacing:** chart and table belong to one section, separated from the next section.
- **States:** loading, no points, ready, failed read.
- **Accessibility:** direct labels or keyboard-accessible hover/tap values; differentiate series by line style/label as well as color; data table remains available.
- **Motion:** entrance animation off; data readable at first paint.
- **Layout:** full-width plot on desktop, concise chart plus table/detail on phone.

### Document action

- **Structure:** document type, record and date, one labeled download action.
- **Variants:** customer quote, internal profitability report, presentation PDF.
- **Spacing:** action follows document summary; no nested cards.
- **States:** unavailable, generating, ready to download, generation error.
- **Accessibility:** describe public/internal audience and file type in text.
- **Motion:** no motion.
- **Layout:** fits the content column; PDF page geometry is specified in `docs/DEMO.md` and verified page by page.

### CRM screen briefs

All screens require an authenticated internal user (`admin`, `operator`, or `viewer`), apply role-based navigation and field projection in Streamlit (`admin` alone accesses `Asistente`, `Operaciones`, `Usuarios`, and financial/internal fields), use the authenticated n8n API as their data source, and show the response source and observation time where the contract supplies them. No screen reads Sheets or PostgreSQL from Streamlit. In the implemented Streamlit app, supplier/offer/quote/order browsing is surfaced through `Registros`, confirmed mutations through `Operaciones`, and user management through `Usuarios`.

| Screen | Primary action | Information priorities 1-3 | Required content | Left out on purpose |
|---|---|---|---|---|
| Dashboard | Crear cotizacion | cotizaciones y pedidos por estado; ventas confirmadas frente a entregadas; rentabilidad estimada con periodo y fuente | period selector, definition/source, period values, order-state counts, conversion rate and next action | placeholder numbers, ungrounded AI summaries and duplicate stat tiles |
| Proveedores | Agregar proveedor | proveedor y estado; ofertas activas y moneda; condiciones que afectan la comparacion | searchable supplier rows, detail view, offer comparison, source and create/edit/deactivate preview | invented country/contact/availability values and hard deletion |
| Cotizaciones | Crear cotizacion | cliente/productos/cantidades; total y estado; evidencia y alternativas | filters, product lines, budget, public total, private cost/margin for admin, source, state, confirmation and separate public/internal report actions | customer contact data not needed for the operation and costs in the public PDF |
| Pedidos | Preparar cambio de estado | order and current state; quote snapshot; allowed next states and history | filters, order details, customer owner, quote link, transition history, preview and explicit confirmation | direct status editing and silent inventory reservation |
| Estadisticas | Aplicar periodo | time-series values; product/provider rankings; conversion and margin definitions | period, currency/unit, source, line/bar chart and equivalent accessible table | unlabelled axes, fabricated data and chart-only values |
| Asistente | Enviar consulta | current session/history; answer and status; grounding evidence and sanitized raw JSON | session control, chat history/input, loading/error/insufficient-data states, evidence panel and raw response JSON | customer channel behavior, private token values and execution payloads containing secrets |

### CRM-01 read-only delivery brief

CRM-01 includes the authenticated shell, dashboard, statistics, and administrative record listings. It does not submit write requests or chat requests; those actions belong to CRM-02. Every displayed value comes from the current n8n read response, includes its source and retrieval time when supplied, and remains grouped by declared currency. Historical or synthetic sources keep their labels.

| Screen | Primary action | Information priorities 1-3 | Required content | Left out on purpose |
|---|---|---|---|---|
| CRM-01 dashboard | Aplicar periodo | quoted, active-order and delivered values; estimated profitability; period, currency and source | date period; quoted totals and estimated profit from Quotes; active and delivered totals from Orders; each definition; source/time; empty, loading, error and missing-configuration states | invented metrics, cross-currency addition, write forms, assistant answers and stale values shown as current |
| CRM-01 registros | Consultar registros | selected allowlisted resource and matching rows; active filters and page; source/time | resource, search, status and page controls; current page and total; row details; provenance; distinct empty/loading/error/offline states | write actions, unlabelled raw JSON, private credentials and historical/synthetic values presented as current offers |
| CRM-01 estadísticas | Aplicar periodo | sourced time-series and status counts; selected period and currency; accessible table equivalent | period, units/currency, source/time, definitions and table values; unknown or empty data shown without zero substitution | unsupported aggregates, currency conversion without a recorded TRM, chart-only values and invented rankings |

### CRM state table

| Path and state | The user sees | Next action | Requests that run | Must not show or run | Leaves by |
|---|---|---|---|---|---|
| Admin sign-in: configuration missing | Spanish explanation that local user credentials are not configured | Configure the local secret or user store | none | dashboard data, a public bypass | configuration |
| Admin sign-in: signed out | labeled username and password fields and sign-in action | Sign in | local password verification only | admin data or credentials in logs | valid/invalid result |
| Data read: loading/unknown | stable placeholder beside the requested region | wait or cancel where safe | one n8n read | empty list, zero values, stale values presented as current | response or deadline |
| Data read: empty | empty explanation and the allowed next action | create when permitted or change filters | none | error state or fabricated records | action/filter |
| Data read: loaded | grounded records, current filters and source/time | select record or primary action | none | private JSON outside the evidence panel | selection/refresh |
| Data read: failed/offline | Spanish cause near the affected data and retry | retry | none until retry | empty state, zero, stale-as-current values | retry/success |
| Write: preview ready | exact target, values, version and consequences | explicit confirmation or cancel | preview only; no commit | a write before confirmation | confirm/cancel/expiry |
| Write: saving | locked controls and unchanged user input | wait or cancel when safe | one commit | second commit or success message | response/deadline |
| Write: rejected/conflict/uncertain | cause and current target state; preserve inputs | edit, reconcile or reload | no blind retry | success claim or duplicate write | user action/reconciliation |
| Assistant: answered/insufficient | response, session history, grounding evidence and sanitized JSON | ask follow-up or start session | one admin chat request per submit | Telegram-private projection or secrets | next message/new session |

## 6. Motion & Interaction

Motion intensity is 1/10. No background or perpetual animation. Keep Streamlit's native hover, pressed, disabled and focus behavior. Requests show a specific status at the point of action; waits end in success, error or timeout. Respect reduced-motion settings for any animation added later.

## 7. Depth & Surface

- **Strategy:** borders-only for structural grouping; do not add card shadows or tonal boxes inside boxes.
- **Rules:** neutral 1 px dividers only where they clarify rows or groups. No colored edge bars, accent outlines around cards, gradients, glass, or decorative badges.
- **Radius:** controls 8 px; small panels 8 px. Avoid nested rounded surfaces.

## 8. Accessibility Constraints & Accepted Debt

Target WCAG 2.2 AA. Verify body contrast 4.5:1, large text and control edges 3:1, visible keyboard focus, keyboard reachability, 24x24 px pointer target minimum, reflow at 320 px, labels, status names, and non-color cues. Fine-pointer controls use `--pymepilot-pointer-target-min` at 24 px; coarse-pointer controls use `--pymepilot-touch-target-min` at 44 px through `--pymepilot-target-min`. This section records the target, not a claim that the UI has passed.

| Debt | Location | Why accepted | Exit |
|---|---|---|---|
| None accepted yet | - | Initial browser captures (`evidencias/crm-qa/`, 2026-11-28) predated multi-role RBAC/operations redesign; a failure must be measured in the current rendered app before it can be accepted. | Run post-redesign browser visual QA and record any approved exception. |

## 9. Ideal State & Gap Ledger

- Sources read: official Class 11 product context; Airtable design reference; UI/UX Pro Max dashboard and chart query; StyleGallery fixed sidebar pattern; frontend taste, layout, state and accessibility guidance.
- Personas and journeys: internal user (`admin`, `operator`, `viewer`) -> first login and role-scoped dashboard/records/statistics; `admin` -> inspect quote/order and evidence; `admin` -> confirm a supplier/offer/status write; internal user -> recover from a missing backend/data source. Customer Telegram is a separate interface and is not styled by this design system.
- Ideal state: the first viewport shows the current page title, relevant period/source, one primary action and grounded data; an unavailable read stays visibly unknown with its cause; a write shows its exact effect before it can be confirmed; private data is only present after admin authentication.

| ID | Screen / state | Gap | Principle | Evidence | Fix | Proof | Status |
|---|---|---|---|---|---|---|---|
| G1 | CRM / post-redesign browser states | Initial captures (`evidencias/crm-qa/`, 2026-11-28) cover `login`, `dashboard`, `records`, and `statistics`, while post-redesign screens (`Operaciones`, `Asistente`, `Usuarios`, PDF role actions) have not yet been captured in a real browser because no browser/driver is installed on the host (`evidencias/qa-final.md`). | Grounding, role isolation, and required content | Initial `evidencias/crm-qa/` + `AppTest` suite passing in `make ci` | Capture empty, loading, error, and populated states across all current CRM routes on a host with Chromium/Playwright. | Fresh post-redesign screenshots at 390/1440, light/dark | Open |
| G2 | CRM / narrow viewport post-redesign | Initial 320 px and 390 px captures (`evidencias/crm-qa/`) verified `login`, `dashboard`, `records`, and `statistics`; post-redesign routes (`Operaciones`, `Asistente`, `Usuarios`) still require real-browser 320/390 px overflow verification. | Reflow and mobile reading order | Initial 320/390 px captures + `app/touch-targets.css` + `AppTest` | Capture 320 px and 390 px reflow and touch-target probes on all post-redesign CRM pages when a browser is available. | 390 px and 320 px overflow probe on all CRM pages | Open |
