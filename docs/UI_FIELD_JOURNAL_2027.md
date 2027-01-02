# ZooLingo Field & Care — UI review

**Scope**: frontend design review stacked on the earlier conservative event-classifier review (PR #3, `3c7cae9afb925c7d57a69c18b3c999a24f7c79d1`). No backend, model, payment, identity provider, or data migration changes. Keep production unchanged until the preview and matching backend are reviewed.

## Design rationale

An acoustic field journal, not a generic AI dashboard. The original amber mark pairs a wave with concentric listening rings; parchment typography and original vector animal artwork establish a product-led overview. The artwork is explicitly illustrative, not a measured signal. The warm ink sidebar groups discover, care, and account routes. Mobile uses a collapsible navigation with 44-pixel controls. The lab uses side-by-side capture and review on desktop, stacked on narrow screens, a finite CSS vector animation, and reduced-motion support. The palette extends to the existing care pages without swapping their routes or storage.

Design references (visual principles only; no borrowed code, logos, or images): [BirdNET App](https://birdnet.cornell.edu/app/) — clear recording entry and candid matching suggestions; [BirdNET Demo](https://birdnet.cornell.edu/demo/) — explicit model-score limits rather than probability of correctness; [Audubon Field Guide](https://www.audubon.org/content/how-identify-birds) — observe and listen in context. These are inspiration, not endorsements or scientific validation for ZooLingo. The VentureOS V2 pattern informed craftsmanship and progressive enhancement, not branding. Local SVG/CSS and existing React/Framer Motion are enough; no 3D library or remote font added.

## What changed

- Overview uses only returned petcare totals, tasks and contacts. Removed hardcoded activity, progress claims, fabricated translation scores, and simulated playback. Loading, empty, and unavailable/authorization messaging remains visible; no fallback fake data. The existing demo care backend can still share sample records: explicitly warn against private inputs.
- Audio lab keeps record/upload, language/voice selection, scripted examples, optional generated sample classification, sample and voice playback, and in-session history. The request result must carry the earlier review's conservative contract (`yamnet` + uncalibrated score, or specifically labeled `scripted_demo`). Unexpected legacy/heuristic output is rejected without showing it. No fake confidence, no clinical advice, no fabricated live audio visualization. Playback is explicit to avoid overlapping output.
- Record controls use browser permission prompts, accessible upload button, drag/drop, 10 MB limit, 30-second recording cap, mono WAV conversion, microphone cleanup and inline denial/format errors. Audio upload invokes the existing endpoint.
- Mobile navigation, escape/focus-managed session dialog, focus-visible controls, skip link, accessible status/errors, true title and favicon. No app auth flow manufactured: backend 401/403 stays an error, and configured hosted authentication must be integrated/verified separately. Existing pricing and secondary care flows are not claimed secure or newly verified.

## Reproduce

`cd frontend && npm ci --legacy-peer-deps && npm run build`

`npm run preview -- --host 127.0.0.1 --port 4175`

From another terminal: `python -m pip install playwright==1.51.0 && python -m playwright install chromium`, then `ZOOLINGO_SCREENSHOTS=/tmp/zoolingo-screenshots python frontend/tests/browser_smoke.py` from repository root. The browser test runs against built UI with explicit synthetic API contract fixtures: desktop/mobile (390 px), reduced motion from first load, keyboard, navigation, authorized dashboard data, denied workspace without substitution, scripted-demo output/history, uploaded audio 422 and denial of legacy heuristics. It blocks external requests and never accesses user recordings or provider accounts. CI uploads screenshots even if a later assertion fails. Local production build and isolated Chromium acceptance succeeded, including 1440 px desktop, clean 390 px mobile and clean reduced-motion contexts. The default browser runtime download was blocked; a separate npm-hosted Chromium executable (not a project dependency) ran the same test via `CHROMIUM_EXECUTABLE`. Screenshots contained only explicitly synthetic fixtures. CI browser status must be read before claiming CI passes.

Remaining gates before release: real auth/account integration, live model and data provenance, consented/appropriate audio, microphone test on target hardware, provider TTS behavior, all secondary care and billing routes, and verified backend availability. A successful fixture browser test is not evidence of actual animal-language translation, real model accuracy, hosted sign-in, or licensed production inference. Preview only; no production promotion.

## Preview build wiring

The first review deployment reported READY but its legacy `@vercel/static` builder only exposed pre-existing tracked dist files instead of compiling Vite. Use root `@vercel/static-build` (distDir `frontend/dist`) with the existing Python API builder, locked frontend install, filesystem-first static assets and SPA fallback `/index.html`. The backend API routes are preserved. The explicit backend `.env` inclusion was removed; use existing hosted environment configuration instead. Source: [Vercel legacy builds semantics](https://vercel.com/docs/project-configuration/vercel-json#builds). Confirm hosted build logs and preview before any promotion.

CI environment correction: the first UI CI job built all 1,663 frontend modules, but Playwright 1.51 did not support the runner’s newly selected Ubuntu 26.04. Dedicated frontend runner pins Ubuntu 24.04 and Python 3.12. That failure was browser setup, not an application assertion. Local fake-microphone test also passed: synthesize browser audio, stop, send valid mono WAV multipart and display fixture abstention. No physical microphone tested. Existing dependency install reported 17 audit advisories (1 low, 6 moderate, 9 high, 1 critical including development dependencies); conduct separate version-specific dependency review before production.
