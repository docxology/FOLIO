# FOLIO inquiry viewer

Sections 1–8 specify the self-contained read-only export. The live workspace uses a separate packaged interface. Its authoring workflow is described in section 9.

## 1. Atmosphere & identity

A working reading room: warm paper, clear ink, visible citations. The title asks the inquiry's question; the working surface compares passages and frame positions. The viewer is a read-only, self-contained export. Its signature is the passage beside its accountable interpretation, with immutable IDs available throughout. The references are the frontend minimalist execution rules and Notion's warm neutral, thin-rule vocabulary, adapted to an inquiry tool rather than a marketing site. Native system fonts keep the export independent of font services.

## 2. Color

| Role / token | Light | Dark |
| --- | --- | --- |
| `--canvas` | `#f7f6f3` | `#191a18` |
| `--paper` | `#ffffff` | `#222320` |
| `--surface` | `#f0efeb` | `#2d2f2a` |
| `--ink` | `#2f3437` | `#eeeee8` |
| `--muted` | `#615d59` | `#bcbab1` |
| `--rule` | `#d8d6cf` | `#4b4d45` |
| `--control-edge` | `#77766f` | `#94978b` |
| `--accent` | `#255d70` | `#a8d0dc` |
| `--accent-wash` | `#e8f0f2` | `#283b40` |
| `--primary-hover` / `--primary-pressed` | `#194a5b` / `#123946` | `#c3e0e8` / `#def0f4` |
| `--observed` / `--observed-wash` | `#346538` / `#edf3ec` | `#bad7b4` / `#2b3b29` |
| `--attention` / `--attention-wash` | `#805711` / `#fbf3db` | `#e4cc8c` / `#413b28` |
| `--conflict` / `--conflict-wash` | `#9f2f2d` / `#fdebec` | `#efb6b0` / `#472f2b` |
| `--on-ink` | `#ffffff` | `#191a18` |
| `--backdrop` | `#191a18b8` | `#080907cc` |

State always has a written label. Color never means truth, quality, approval, or evidence strength. Unassessed, unobserved, abstained, inapplicable, unavailable, historical and ambiguous remain distinct.

## 3. Typography

UI and body use `-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`; inquiry title and exact source quotations use `Georgia, "Times New Roman", serif`. IDs inherit the UI font and wrap anywhere rather than forcing a third downloaded family. Scale tokens: `--type-xs: 0.875rem`, `--type-sm: 0.875rem`, `--type-body: 1rem`, `--type-lead: 1.125rem`, `--type-section: 1.5rem`, `--type-title: 2.5rem`. Body line height 1.6; headings 1.15. Mobile title uses the section scale. Source text preserves whitespace and Unicode exactly; notices and reading prose use the reading measure.

## 4. Spacing & layout

Four-pixel base: `--s1: 4px`, `--s2: 8px`, `--s3: 12px`, `--s4: 16px`, `--s5: 20px`, `--s6: 24px`, `--s8: 32px`, `--s10: 40px`, `--s12: 48px`, `--s16: 64px`. `--content: 1360px`, `--reading: 74ch`, `--dialog: 1100px`; controls have `--target: 44px`; radius `--radius: 4px`. Compact layout raises body text to 17px and secondary text to 15px at 700px; gutters use 16px there, 40px otherwise. No fixed desktop width is imposed on source or IDs.

Layout: inquiry export - align heading, filters, comparison and audit material in one reading flow -> page-grid (https://github.com/changeroa/StyleGallery/blob/main/patterns/grid-repetition/page-grid.md); scroll owner: document; anti-patterns: no fixed shell, competing content scroll areas, CSS visual reordering, or decorative layout roles.

Layout: passage inspection - keep quotation, frame definition and attributed assessment together -> supporting-pane (https://github.com/changeroa/StyleGallery/blob/main/patterns/split-sidebar/supporting-pane.md); scroll owner: dialog; anti-patterns: no independently scrolling nested panes or permanently hidden source context. On narrow screens panes stack in DOM order.

Layout: administrative agenda and action ledger - compare existing work and accountable histories in one reading flow -> page-grid (https://github.com/changeroa/StyleGallery/blob/main/patterns/grid-repetition/page-grid.md); scroll owner: document; anti-patterns: no scientific ranking, fixed-height clipped histories, or hidden pages removed from the export. Pagination controls bound rendering while retaining all embedded items.

The matrix is an accessible long-form table (passage × frame position) rather than a wide pivot. This keeps every cell readable at 390px without two-dimensional scrolling. Desktop columns align for comparison; mobile each row retains its header labels.

## 5. Components & screen brief

- **Primary action:** inspect a passage-position cell. Each result has an accent button. The first matching passage, position, state and Inspect action appear before source gaps and history links at every width. The complete comparison follows its filters. Theme and filter reset are secondary controls.
- **Information priorities:** (1) inquiry question and explicit universe; (2) attributable passage-position states; (3) source gaps, policy denominators and provenance.
- **Left out on purpose:** score tiles, charts implying a truth score, decorative icons, promotional copy, network links, arbitrary relation diagrams and entry animation. All content is immediately readable.
- **Required content:** inquiry name, question, definition, scope and rationale; immutable IDs; document, frame, state and freshness filters; state legend; exact passage and Unicode offsets; structural locators; frame and position definitions, scope, mode and relation status; assessment state, stance, engagement, uncertainty, confidence, applicability and rationale; evidence access, verification, directness, limitations and dependency clusters; run assessor, adapter/provider/model and versions; review history; historical and ambiguous results; unavailable material and reasons; policy authority, metric, denominator, exclusions, targets and deviations; selected source gaps; full exact source text.

**Form field:** visible label above native select, 44px minimum height, neutral rule; selected value visible. Default, hover, press, focus-visible and applicable disabled states. Compact screens collapse the filter form with a visible active-filter count. Filter results announce their count in a polite live region. Reset is available after an empty result.

**State label:** semantic text plus tonal wash for observed/conflicting/attention states; neutral text for missingness. Always readable in both themes. A legend gives each state's meaning.

**Comparison row:** source quotation preview, frame and position, state/freshness labels and an Inspect button; neutral horizontal rules. Full quotation remains in dialog and source browser. Empty results explain that filters can be reset. An inquiry with no selected anchors shows source gaps explicitly.

**Detail disclosure:** native `details` / `summary`, with 44px summary target, supports Enter/Space. Used for compact filters, policy methodology, full source text and raw attributable records. Opening a diagnostic disclosure reveals the precise retained reason behind the plain-language notice.

**Inspection dialog:** native `dialog`, named by its heading. The opaque Close row meets the scrollport edge; its labeled button and close glyph stay visible while the dialog scrolls. Opening focuses Close; Escape closes; closing returns focus to the invoking control. Verified quotation and locators precede frame details. An unverified retained quotation is labeled separately from the document's source availability; a verified excerpt at valid recorded offsets remains inspectable. Assessment history follows. No-assessment, unavailable, historical and ambiguous cases state why. Read-only source uses `pre` with wrapping. No editing, remote loading or workspace mutation.

**Agenda and ledger extension brief:** primary action remains Inspect. Information priorities remain inquiry, passage comparison, then administrative work and retained history. Required additional content: paginated administrative agenda, exact gap excerpts with half-open Unicode spans and structural locators, separate citation eligibility and revision freshness, action alternatives and falsification conditions, every retained action decision and outcome with its recording-time review status, human-readable frame operation and reanchor histories, and field-labeled provenance links. Left out on purpose: experiment execution controls, automatically proposed experiments, scientific ranks, implied approval from an observed outcome, and a latest-review-wins summary.

**Administrative row:** category, existing-record reason, compact immutable reference labels and an Inspect button with full selectable references; neutral rules and shared pagination. Empty agenda states that no work of these categories was projected. Source gaps and action ledger use the same paginated pattern. Next and Previous focus the new named results region and bring its first items into view. Every page is already embedded; no background loading or truncation occurs.

**Provenance disclosure:** field, role, target kind and immutable target identity accompany each outgoing or incoming link. A record target can be inspected in the same native dialog; source/text blob and fingerprint targets are explicitly labeled. Eligibility labels describe verified citation inputs, unavailable data or mismatch and remain independent of review decisions and freshness.

## 6. Motion & interaction

No asynchronous loading occurs: the export embeds all data. Native dialog and disclosures provide immediate feedback. Controls use full-opacity backgrounds for hover and press, with a 120ms color transition that is immediate under reduced motion. Focused controls use the accent ring, and disabled controls retain readable labels. Theme offers System, Light and Dark; System follows live OS preference changes without storage or network. A single export does not persist preferences across machines.

## 7. Depth & surface

Borders-only. Neutral one-pixel rules separate sections and rows; no shadows, colored side bars, gradients or accent outlines. Paper panels use the next surface tone. The dialog uses a neutral border and the explicit backdrop token. Corners use the four-pixel radius.

## 8. Accessibility constraints & verification

WCAG 2.2 AA target: 4.5:1 body contrast, visible keyboard focus, 44px targets, full keyboard operation, native table semantics, visible form labels and explicit missingness. Reader personas are a researcher comparing positions, a keyboard-only reviewer opening historical assessments, and a low-vision reader using mobile zoom/dark theme. Successful tasks are filtering, inspecting exact citations, finding assessment provenance, distinguishing unavailable from unobserved, and reading denominator rules.

Browser verification should exercise actual exports at 390px, 1440px, and 1920px in both themes. Check dialog focus, Escape, focus return, persistent Close, filters, pagination, untrusted text rendering, and states for empty, historical, ambiguous, unavailable, and mismatched inputs. Confirm that conflicting and unreviewed actions and historical outcomes retain distinct labels. Inspect network activity to verify that the export loads no external assets. Unit, security, and strict Python checks complement the browser checks.

## 9. Live workspace authoring

The live workspace catalog opens an inquiry inspector with its explicit selections, cell states, and exact source links. In write mode, authoring controls keep evidence selection, inquiry publication, assessment revision, and review as separate actions. An exact citation preview displays the quotation, Unicode range, hashes, parser, and locators inline so that verification preserves the active draft. Controls for revising a changes-requested assessment appear on the eligible current record, while earlier assessments and decisions remain accessible in history.

Exercise the workflow with the same target anchor and frame before and after adding evidence. Confirm that a saved revision begins unreviewed, a review applies to that exact revision, and navigation can reopen the earlier decision and quote. Keyboard and small-viewport checks should keep the form labels, validation feedback, and selected evidence accessible while the inquiry inspector is open. [Live authoring](docs/live-authoring.md)

## 10. Loopback boundary & embedded data

The live workspace binds only to `127.0.0.1`. Every request must carry this server's exact `Host`; a supplied `Origin` must equal its loopback URL. Authoring `POST`s additionally require that `Origin`, `Sec-Fetch-Site: same-origin`, and the per-process token header, so DNS-rebinding, `null`-origin, other-port, and cross-site requests are refused with `403` before any body is read. Bodies need one decimal `Content-Length` within the route's budget; missing, repeated, signed, non-decimal, chunked, encoded, or `Expect` framing is a `400`/`411`, an oversize body is a `413`, and an unsupported content type is a `415`. JSON authoring bodies must be UTF-8 without a BOM, syntactically valid, and free of duplicate keys or non-finite numbers (`400`) before schema validation (`422`). Unexpected faults return a generic `500` JSON error, and a client that disconnects early is not logged. Every response carries `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `no-store`, and frame/opener/resource isolation headers.

Offline exports embed inspection data as JSON in which `<`, `>`, `&`, U+2028, and U+2029 are escaped, so `</script>`, `<!--`, and entity text in sources and metadata stay inert data that decode to exactly the retained value. Packaged CSS and JavaScript may not contain `</script`, `</style`, or `<!--`; their hashes authorize the inline code. Scripts write untrusted text only through `textContent`; SVG helpers refuse event-handler, `href`, `src`, and `style` attributes.

Inside the live inspector, switching records from the comparison-role header keeps the original opener, so Close and Escape return focus to the page control that first opened the dialog. A failed read moves focus to the dialog title. Changing among the P3IF 3D, planar, and Table views announces the shown view and current snapshot stage in a polite status region.
