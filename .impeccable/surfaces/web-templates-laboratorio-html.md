---
version: 1
slug: "web-templates-laboratorio-html"
primary_target: "web/templates/laboratorio.html"
related_targets: []
---

# /laboratorio — surface brief

Scope: new page inside the existing Flask UI on port 5000. Visitor mode: Operate. Audience: the local operator; single-user. Auth y facturación quedan explícitamente fuera de esta etapa. Task: turn a brief into a typed job spec, preview the plan, follow progress, and open the published artifact in the existing gallery. Proof/content: real assets and real output files from `web/static/generacion/`. Constraints: no new port, no shell execution, no automatic paid call, no changes to the gateway or incumbent gallery.

Chosen direction: extend the incumbent dark Operate console; no separate visual world.

## Direction contract

THESIS: A control room for local creative engines, not a chat box that pretends to be magic. It shows the plan and the machine state before anything runs; the category-default prompt-only playground is refused.

OWN-WORLD: Near-black ground `#0a0a0f`, card surface `#12121a`, teal `#00d4aa` reserved for the primary action and live state, muted `#888` for metadata, system UI type, 1px `#2a2a3a` borders, 8px radii. Compact status chips and a two-column workbench; the language is technical and calm.

STORY: The operator sees one prompt field, the chosen engine and a readable plan; after confirming, they watch a job move through queued → running → published; the artifact lands in the gallery without leaving the page.

FIRST VIEWPORT: At desktop width, a left column with the brief textarea and a compact engine selector, a primary "Ver plan" button directly under it; a right column showing the plan preview and the live job list with status chips. At mobile width, the same order stacked with the primary action still above the fold. A single line links back to the gallery.

FORM: Existing Operate console pattern; no concept roll because this is a precise extension inside an established world. seed: none (pinned) — "un solo dashboard" / "que sea funcional y que tenga todo lo necesario para trabajar independiente".

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.
