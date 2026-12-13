# Model catalog single source (config.yaml)

Objective: one authoritative model catalog in `config.yaml` (descriptions + job targets + aliases) consumed by web and worker; observable behavior unchanged. Branch: `feat/model-catalog`. Delivery: work-unit commits on the branch, no push without user decision. Test runner: `python3 -m pytest` (focused files per task, full suite at close). Route: inline (single writer, no Writer trigger).

## Specs

- S1 — User request (verbatim): "empeza con odd, y quiero recordar que ahora el proyecto funciona, no quiero romper todo,asi que va a tener que hacer test robustos."
- S2 — Scope agreed in prior turn (verbatim fragments): "Catálogo único de modelos derivado de `config.yaml`" as step 1 before new video models; sources to consolidate: `MODEL_DESCS` in `web/app.py`, `_target_for_kind` in `src/jobs/worker.py`. Out of scope for this feature: `contenido-visual-ia` repo (`gen_avatar_local.py` MODEL_PATHS), front template de-inlining, ComfyUI client unification (separate later features).
- S3 — Behavior preservation: `/api/models` JSON (`desc`, `ctx`, `default_model`) and job route resolution (kind→model, payload override, alias `flux`→`flux-schnell`, unknown kind→`sdxl`) must be identical to pre-refactor. Descriptions move verbatim (24 entries, incl. 7 legacy names without a `config.yaml` model entry); no description text edited.
- S4 — Robust tests first: golden characterization fixture generated from current `MODEL_DESCS` before any source change; loader unit tests (synthetic configs, precedence, missing sections); endpoint test with mocked router; worker matrix tests. New code in `src/registry/catalog.py`, reusing the canonical loader in `src/registry/config.py` (`CONFIG_PATH` anchored at repo root).
- S5 — Risk (high-risk item 3): `/api/models` response and job routing are consumed by `web/templates/index.html` and job producers; shape/semantics frozen by S3 tests. Independent verifier at feature end (named item 3).

## Tasks

- T1 (S3, S4) inline: Golden fixture `tests/golden_model_descs.json` from current `MODEL_DESCS` + characterization tests `tests/test_model_catalog.py` (loader, endpoint, worker matrix, validation). RED against pre-refactor code where applicable (loader does not exist yet).
- T2 (S2, S3) inline: Add `descriptions:`, `job_targets:`, `aliases:` to `config.yaml` (verbatim strings); add `src/registry/catalog.py` pure loader functions. No consumer switched yet.
- T3 (S2, S3) inline: Switch `web/app.py` `/api/models` to catalog (single config load; remove `MODEL_DESCS` dict and duplicated load blocks). Golden/endpoint tests green.
- T4 (S2, S3) inline: Switch `worker._target_for_kind` to catalog `job_targets`/`aliases`, preserving exact semantics. Existing `test_qwen_image_job.py` green.
- T5 (S3, S4, S5) delegated verifier: Full suite + live smoke (restart `model-router-web`, curl `/api/models` and `/generacion`). Independent verifier at feature end for item 3.

## Log

- L1: "empeza con odd, y quiero recordar que ahora el proyecto funciona, no quiero romper todo,asi que va a tener que hacer test robustos."
- L2 (2026-12-13): Exploration evidence — `MODEL_DESCS` (24 entries) in `web/app.py:419-444`, consumed at `:494`; `_target_for_kind` in `src/jobs/worker.py:118-127`; `config.yaml` models carry service/port/health/vram/args but no desc/job fields; canonical loader `src/registry/config.py:20-32`; baseline `test_qwen_image_job.py` + `test_opencode_valuation.py` = 20 passed. 7 legacy descs have no config model entry (`coder-30b-128k`, `coder-30b-150k`, `coder-30b-a3b`, `coder-q5-65k`, `qwen3-14b-190k`, `qwen3-27b-xl`, `vision-7b`); `nimble-9b-decision` and `sdxl` have desc "" today.
- Design decision: `config.yaml` gains top-level `descriptions:` (all 24 strings verbatim), optional per-model `desc:` with precedence over the map, `job_targets:` (video/i2v/avatar/image/default), `aliases:` (flux→flux-schnell). `validate_config` validates targets/aliases only when sections present. Accepted edge change: if `config.yaml` cannot be loaded, descriptions degrade to "" (today the static dict survived that failure; the config is already authoritative for ctx/default and required by the gateway).
