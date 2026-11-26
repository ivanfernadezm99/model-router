# Creative Bridge — Laboratorio (single-user local UI)

Branch: `feature/creative-bridge-laboratorio` · Delivery: `ask-on-risk` · Runner: `pytest -q tests/`

## Specs

- **S1** — "bueno ahora el tema es compaginar todo esto en un front que sea lindo, tenemos skill de diseño si hay que arreglar mode-router, que sea funcional y que tenga todo lo necesario para trabajar independiente, con seguridad o sea que no me rompa nada del sistema, porque uno de los objetivos a largo plazo es poner usuarios y poder vender este producto."
- **S2** — "monousuario esta bien por ahora y si actualiza impecable, y despues tengo otras skill de diseño que son muy buenas pero vamos a probar con esto primero".
- **S3** — "no quiero nada de pago, de última creamos canciones por IA local o como salga, le encontramos la vuelta" (policy update: Suno is a last-chance fallback only, paid calls require explicit per-call approval).
- **S4** — "un solo dashboard" / "No crear dashboards separados en puertos distintos" — the Laboratorio lives inside the existing Flask app on port 5000; no new port, no new standalone UI.
- **S5** — "El JSON debe caer en un schema tipado (Pydantic), con enums cerrados y valores sanitizados, y el dispatcher tiene que correr con allowlist y --dry-run primero. Nunca shell=True con texto que vino del modelo." (security boundary derived from the earlier accepted analysis; LLM output is never a command string).
- **S6** — Gallery contract (verified): `web/static/generacion/` is the source of truth, a pure filesystem scan in `web/app.py`; publish with temp + atomic rename; do not promise sidecar metadata JSON without changing `_asset_note`.
- **S7** — Audio chain: local MusicGen / procedural / CC0 first, HyperFrames or edge-tts voice, Suno only as explicit last resort behind human approval. No automatic spend.
- **S8** — Impeccable v4.11.1 is installed; new surface uses `init` → `new-work`; mode `Operate`; inherit the incumbent dark token world (`--bg #0a0a0f`, `--accent #00d4aa`). Finish with detector + first-viewport captures + design-probe.
- **S9** — "auth y facturación no va en esta etapa asi que actualiza los md, y avancemos, decime que me falta para terminar esto y poder probarlo, tenes los modelos locales de música descargados?" — auth, tenancy, quotas and billing are out of scope for this stage; no code, docs must say so explicitly.
- **S10** — "avanza, baja un modelo interesante de música porque quiero que suene bien, sería ideal algo que reemplazara a suno, nose si hay, tengo un sistema instalado para bajar cosas, busca en engram, fijate los fallos que hay y arreglalos" — download a good local music model using Mister Download Manager (Engram #5335) and fix the failing tests.

## Tasks

- **T1** (S1, S2, S8, inline): capture product truth in `PRODUCT.md`, surface brief with direction contract, mirror to Engram. No product invention beyond confirmed brief.
- **T2** (S3, S4, S5, S6, S7, inline): backend job contract — typed spec with closed enums, plan preview / dry-run, driver registry allowlist, safe publish, job status, tests first (RED → GREEN).
- **T3** (S1, S4, S8, inline): `/laboratorio` page inside the existing Flask app, Operate mode, incumbent visual world, prompt + plan preview + job list + gallery link. Register blueprint without touching model gateway behavior.
- **T4** (S1, S5, S8, inline): security and verification pass — CSRF, path validation, timeouts, no secrets in browser, feature flag, detector, first-viewport captures, design-probe, focused tests and suite.
- **T8** (S10, inline): download ACE-Step 1.5 GGUF set with Mister Download Manager and stand up its local server/driver as the free, commercial-licensed replacement for Suno.
- **T9** (S10, inline): restore `model-router-redis` on 127.0.0.1:6379 so the pre-existing failing tests pass; verify the full suite.

## Log

- **L1** — "bueno ahora el tema es compaginar todo esto en un front que sea lindo, tenemos skill de diseño si hay que arreglar mode-router, que sea funcional y que tenga todo lo necesario para trabajar independiente, con seguridad o sea que no me rompa nada del sistema, porque uno de los objetivos a largo plazo es poner usuarios y poder vender este producto."
- **L2** (user answer) — "monousuario esta bien por ahora y si actualiza impecable, y despues tengo otras skill de diseño que son muy buenas pero vamos a probar con esto primero".
- Worktree was already dirty on `master` (multiple modified files including `web/app.py` and templates). Feature branch created from that state. Never stage unrelated pre-existing modifications; commits must contain only this feature's hunks.
- T1 done: `PRODUCT.md` written with confirmed brief (single-user, no auth, one dashboard, local-first, Suno gated). Surface brief written at `.impeccable/surfaces/web-templates-laboratorio-html.md` with six-block direction contract; inherited incumbent dark Operate world, no concept roll (precise extension). Impeccable updated to v4.11.1.
- T2 done (RED→GREEN): `tests/test_laboratorio.py` written first (9 tests); `web/laboratorio.py` implements closed enums, dry-run plan, CSRF, gateway submit with timeout and audit log. Focused: 9 passed.
- T3 done: `web/templates/laboratorio.html` (Operate workbench, two columns, incumbent tokens), blueprint registered in `web/app.py` with `LABORATORIO_ENABLED` flag and both import paths (`web.laboratorio` under pytest, `laboratorio` under `python3 web/app.py`). Service restarted; `/laboratorio` and `/generacion` both 200.
- T4 done: design-probe audit exit 0, 0 blockers, 0 drift, 3 borderline tap-target warnings (nav anchors 44x46 at <=768px); impeccable detect --json exit 0 with [] on shipped files. Full suite: 232 passed, 13 failed — identical failures with `LABORATORIO_ENABLED=0`, cause is pre-existing Redis 6379 down, not this change. Finish review: degraded in-thread (agent `impeccable-finish-reviewer` unavailable), disposition ship. No DESIGN.md rewrite: this is an extension of the incumbent world.
- Work unit commit: `2b0a7c1` (`feat(web): add isolated Laboratorio studio surface with typed job contract`), 7 files, 714 insertions. Only this feature's hunks were staged; pre-existing dirty files were left untouched.
- T5 done (RED→GREEN): `web/laboratorio_store.py` with SQLite job state and atomic gallery publish; 6 tests in `tests/test_laboratorio_store.py` passed. Default DB lives outside the repo at `~/.local/share/model-router/laboratorio/jobs.sqlite`.
- T6 done (RED→GREEN): `web/laboratorio_drivers.py` with Pillow (real PNG), RAEA (argv + LD_LIBRARY_PATH), HyperFrames (npx argv), Suno (typed payload, configured endpoint only) and allowlist dispatch; 6 tests passed. Wired into the blueprint with background threads; UI engine options enabled.
- Verification: 22 focused tests pass. Live smoke with `engine=pillow` produced job `e83dc34f…`, status `published` and artifact visible in `/generacion`; test artifacts were removed afterwards. Full suite: 246 passed, 12 pre-existing failures (Redis 6379 down, same with LABORATORIO_ENABLED=0). Design-probe exit 0 (0 blockers, 3 borderline nav tap targets) after fixing select/table overflow at 360/414px. Detector `[]`.
- Work unit commit: `62565c3` (`feat(laboratorio): wire local drivers, persistent jobs and atomic gallery publish`), 8 files, 518 insertions. An unrelated commit `dd26fd4` (gateway Qwen3-Coder) appeared on the branch from outside this task; not staged or authored here.
- 2026-11-26 (verbatim): "auth y facturación no va en esta etapa asi que actualiza los md, y avancemos, decime que me falta para terminar esto y poder probarlo, tenes los modelos locales de música descargados?" → PRODUCT.md, surface brief and this tracker updated: no auth/billing code or stubs this stage.
- Model inventory: Kokoro voice ONNX present at `/home/servidor/.cache/hyperframes/tts/models/kokoro-v1.0.onnx` (311 MB); NO MusicGen or Stable Audio weights on any disk (only ComfyUI blueprints and an audiocraft skill with docs, no weights). `edge_tts` and Coqui `TTS` Python packages are installed.
- T7 done: voice wired into the render path (`render_voice` with Kokoro local / `es-AR` edge_tts, `attach_audio` with ffmpeg, mux only for MP4). 3 new tests (RED→GREEN), 25 focused tests pass. Live `hyperframes tts` with `ef_dora --lang es` produced 2.4 s / 114 KB WAV from the local ONNX model.
- Docs updated: PRODUCT.md, surface brief, README and this tracker state that auth, tenancy, quotas and billing are out of scope for this stage, with no stubs. README documents how to test the Laboratorio.
