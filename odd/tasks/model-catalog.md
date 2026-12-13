# Model catalog single source (config.yaml)

Objective: one authoritative model catalog in `config.yaml` (descriptions + job targets + aliases) consumed by web and worker; observable behavior unchanged. Branch: `feat/model-catalog`. Delivery: work-unit commits on the branch, no push without user decision. Test runner: `python3 -m pytest` (focused files per task, full suite at close). Route: inline (single writer, no Writer trigger).

## Specs

- S1 — User request (verbatim): "empeza con odd, y quiero recordar que ahora el proyecto funciona, no quiero romper todo,asi que va a tener que hacer test robustos."
- S2 — Scope agreed in prior turn (verbatim fragments): "Catálogo único de modelos derivado de `config.yaml`" as step 1 before new video models; sources to consolidate: `MODEL_DESCS` in `web/app.py`, `_target_for_kind` in `src/jobs/worker.py`. Out of scope for this feature: `contenido-visual-ia` repo (`gen_avatar_local.py` MODEL_PATHS), front template de-inlining, ComfyUI client unification (separate later features).
- S3 — Behavior preservation: `/api/models` JSON (`desc`, `ctx`, `default_model`) and job route resolution (kind→model, payload override, alias `flux`→`flux-schnell`, unknown kind→`sdxl`) must be identical to pre-refactor. Descriptions move verbatim (24 entries, incl. 7 legacy names without a `config.yaml` model entry); no description text edited.
- S4 — Robust tests first: golden characterization fixture generated from current `MODEL_DESCS` before any source change; loader unit tests (synthetic configs, precedence, missing sections); endpoint test with mocked router; worker matrix tests. New code in `src/registry/catalog.py`, reusing the canonical loader in `src/registry/config.py` (`CONFIG_PATH` anchored at repo root).
- S5 — Risk (high-risk item 3): `/api/models` response and job routing are consumed by `web/templates/index.html` and job producers; shape/semantics frozen by S3 tests. Independent verifier at feature end (named item 3).

## Tasks

- [x] T1 (S3, S4) inline: Golden fixture + characterization tests. RED observed (15 failed / 4 passed pre-refactor). Commit `7146446`.
- [x] T2 (S2, S3) inline: `config.yaml` sections + `src/registry/catalog.py` + `validate_config` checks. Commit `dc87537`.
- [x] T3 (S2, S3) inline: `web/app.py` switched to catalog (MODEL_DESCS removed, single load). Commit `16b69bd`.
- [x] T4 (S2, S3) inline: `worker._target_for_kind` switched to catalog; source-text test `test_web_descs_include_opencode` migrated to catalog assertions. Commit `c469a43`.
- [x] T5 (S3, S4, S5) verifier: Independent verifier PASS on S1-S5, 0 blockers; durable probes added as tests. Commit `167540a`. Full suite 294 passed (pre-probe); live smoke `/`, `/generacion`, `/api/models` all 200 with real descs from config.

## Log

- L1: "empeza con odd, y quiero recordar que ahora el proyecto funciona, no quiero romper todo,asi que va a tener que hacer test robustos."
- L2 (2026-12-13): Exploration evidence — `MODEL_DESCS` (24 entries) in `web/app.py:419-444`, consumed at `:494`; `_target_for_kind` in `src/jobs/worker.py:118-127`; `config.yaml` models carry service/port/health/vram/args but no desc/job fields; canonical loader `src/registry/config.py:20-32`; baseline `test_qwen_image_job.py` + `test_opencode_valuation.py` = 20 passed. 7 legacy descs have no config model entry (`coder-30b-128k`, `coder-30b-150k`, `coder-30b-a3b`, `coder-q5-65k`, `qwen3-14b-190k`, `qwen3-27b-xl`, `vision-7b`); `nimble-9b-decision` and `sdxl` have desc "" today.
- Design decision: `config.yaml` gains top-level `descriptions:` (all 24 strings verbatim), optional per-model `desc:` with precedence over the map, `job_targets:` (video/i2v/avatar/image/default), `aliases:` (flux→flux-schnell). `validate_config` validates targets/aliases only when sections present. Accepted edge change: if `config.yaml` cannot be loaded, descriptions degrade to "" (today the static dict survived that failure; the config is already authoritative for ctx/default and required by the gateway).
- L3 (2026-12-13): T1 RED — `tests/test_model_catalog.py` on pre-refactor code: 15 failed (catalog module absent, validation missing), 4 passed (golden characterization of endpoint/worker). Fixture generated from live `MODEL_DESCS` via AST literal_eval, never hand-copied.
- L4 (2026-12-13): T2 — sections inserted into `config.yaml` (+40 lines, rest of file untouched), round-trip equality vs golden asserted by script and tests. Catalog tests green (31 with registry).
- L5 (2026-12-13): T3 — `/api/models` single-load via catalog; script-mode import fallback in `_model_catalog()` verified by verifier probe (cwd=`web/`). Differential: endpoint dump byte-identical vs baseline tree for 25 names (verifier).
- L6 (2026-12-13): T4 — one existing failure found and fixed properly: `test_web_descs_include_opencode` read source text of `web/app.py`; migrated to catalog assertions (same intent, golden still pins exact strings). Routing matrix 36/36 vs AST-extracted legacy function (verifier).
- L7 (2026-12-13): T5 evidence — full suite `294 passed` (29s, 0 failed; earlier 12 Redis failures from a prior feature did not reproduce). Live smoke on restarted `model-router-web`: `/` 200, `/generacion?page=1` 200, `/api/models` 200 with real desc/ctx/default_model. Independent verifier (item 3): PASS S1-S5, blockers none; advisories: A1 accepted edge above, A2 alias-deletion blind spot closed by durable probe `test_config_declares_alias_explicitly`, A3 new validation intended. Verifier scratch (2.1 GB in /tmp/opencode) removed by parent.
- L8 (2026-12-13): Pending user decisions: push/merge of `feat/model-catalog` to `master` on GitHub; restart of the gateway service to load the new worker code in production (web already restarted and verified live). Working tree leftovers untouched by design: `logs/router-errors.log` modified, untracked `.design/`, `.gemini/`, `tmp/`.
