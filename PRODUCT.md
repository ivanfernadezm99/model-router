# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary user: the local operator working on this machine, authoring marketing and product visual content (Enlaces Chaco and related projects) from a single browser UI. They know the underlying tools and want one place to drive them without jumping between terminals and repositories.

Auth and billing are explicitly out of scope for this stage. The product is a single-user local tool. A commercial product with users is a long-term goal, but this release builds none of the identity, tenancy, quota or billing machinery and leaves no stubs for it.

## Product Purpose

Turn a natural-language brief into a finished visual artifact — image, video, voice and music — using the local AI stack, then publish it into the existing gallery. Success means the operator can work independently from one page, without shell commands, and without breaking the model gateway, the gallery or the rest of the machine.

## Positioning

A single Studio surface over already-owned local engines: Pillow/FFmpeg for fast brand pieces, HyperFrames for editable narrative and effects, RAEA for GPU/3D compositions, and a locally hosted songs API as the only external fallback. The differentiator is that generation stays local and costs nothing by default, and the UI never turns model output into executable commands.

## Operating Context

- Flask UI on port 5000 at `/generacion`; gallery source of truth is `web/static/generacion/` (filesystem scan, no index).
- Jobs run through the existing RabbitMQ gateway and worker; the Studio submits typed specs, not shell strings.
- Authoring skills: `remotion-to-hyperframes`, `hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`.
- Songs API is a local container at port 8001 with `MUSIC_PROVIDER=suno` via `api.sunoapi.org`; it is a paid last resort only.
- Hardware: RTX 3090 24 GB; render work is batched by turns, not run concurrently with the LLM and other GPU jobs.

## Capabilities and Constraints

- One page inside the existing Flask app; no new port and no second dashboard.
- Single-user local mode. No login in this release (confirmed decision).
- Typed job spec with closed enums, plan preview before execution, driver allowlist, no `shell=True`, path validation, timeouts and an audit record.
- Audio policy: local ACE-Step 1.5 GGUF (MIT, commercial-ready) is the default music bed; local Kokoro narration and procedural/CC0 alternatives stay free; Suno only on explicit per-call approval; no automatic spend.
- Gallery publication by temp file plus atomic rename; the gallery reads only `.png`/`.mp4` from its folder.
- Out of scope for this stage: auth, multi-user tenancy, quotas and billing. Nothing in this release prepares or stubs those features.
- Commercial licensing caveat: MusicGen weights are CC-BY-NC and Stable Audio Open uses a community license; commercial deliverables use procedural or CC0 music unless a commercial license is obtained.

## Brand Commitments

Name: Model Router, surface named "Laboratorio". Incumbent visual world: near-black ground (`#0a0a0f`), teal accent (`#00d4aa`), system UI type, compact cards and status colours. Brand content belongs to Enlaces Chaco; use real assets and real product screens, never invented claims.

## Evidence on Hand

- Existing UI: `web/templates/generacion.html` (400 lines), `web/templates/index.html`, `web/static/style.css`.
- Feature analysis: `odd/tasks/creative-bridge-laboratorio.md`, Engram observations #5573, #5574, #5576, #5577, #5578.
- Local engines: `/home/servidor/raea/target/release/raea`, HyperFrames skills, `contenido-visual-ia` pipeline (30 tests OK).
- Songs API verified healthy at `localhost:8001` and `canciones.enlaceschaco.ar`.

## Product Principles

1. Local first: default generation costs nothing and stays on owned hardware.
2. The UI is a control surface, never an arbitrary command runner.
3. One dashboard: new capability joins the existing app instead of creating a new port.
4. Preview before spend: show the plan, and ask before any paid call.
5. No auth or billing this stage: keep it a safe, single-user local tool; decide the commercial model later.
