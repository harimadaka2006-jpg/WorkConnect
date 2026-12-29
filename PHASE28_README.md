# Phase 2.8 — Marketplace AI integration

This patch adds the live inference API, persistent indexing worker, authenticated marketplace search/recommendation/classification/screening/voice APIs, isolated tests, and local Windows startup scripts. The original standalone AI modules and SQLite data are retained untouched. No migration or new package is required by this patch; it uses the existing backend httpx and AI dependencies.

## Installation (PowerShell, project root)

1. Stop the old standalone unified API (port 8000), if running. Do not delete any SQLite database or model files.
2. Extract the ZIP to a separate folder. From the actual `recomanded_system` root, run the extracted `Install-Phase28.ps1` with `-ProjectRoot (Get-Location).Path`. This preflights conflicting files, adds new ones and appends two router-registration lines to the existing router. It saves a router backup in the extracted directory. It does not overwrite existing differing source files.
3. Initialize the internal token with `powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 init`. The generated token is stored outside the repository under your Windows user local app data. Do not share the file or token. This process-scoped ExecutionPolicy option does not change system-wide execution policy.

## One deterministic verification stage

Use the development MySQL database, with the MySQL service running. Stop backend/worker services while running the regression to avoid interfering with tests.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 verify -DevDatabase
```

Expected if all original tests remain: 17 AI tests (7 old + 10 new); 758 backend tests (731 old + 27 new), then Alembic and both pip checks. The new backend tests require your real MySQL environment. They include fake inference contracts, not actual model inference. The new AI-side tests reuse the original algorithms with a deterministic test encoder/scorer. No model downloads should be needed for this verification.

## Live services (separate PowerShell terminals, all from project root)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 ai
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 indic
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 backend
```

AI: 127.0.0.1:8002; Indic: 127.0.0.1:8001; backend: 127.0.0.1:8000. Wait for service startup to finish before running smoke tests. Use only one GPU model-serving process. Do not start the old unified API concurrently. The source README confirms the root AI `.venv` previously supported both AI services; the historical `.indic_venv` remains a fallback if required. The AI service requires a matching internal token; backend calls use fixed loopback URL and no proxy. The regional service is still the original trusted localhost service.

Run the actual inference smoke checks from another terminal:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 smoke -DevDatabase
```

The smoke script creates uniquely scoped development users/jobs, generates real vectors through E5, exercises actual authenticated backend APIs, and deletes only its own records on normal exit. It also runs Telugu and Hindi voice samples if the existing `job_ai_engine/samples/telugu.m4a` and `hindi.m4a` are present. To test English, record a short phrase such as "I need paddy harvesting work" and supply its file:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 smoke -DevDatabase -EnglishAudio 'C:\path\english.m4a'
```

Missing recordings are explicitly skipped, not counted as passed. Compare transcripts and results to what was actually spoken. An uncached model (including the first Whisper initialization) may require a model download. The smoke also prints a six-query multilingual diagnostic (P@3, recall@3, MRR, NDCG@3), request latency and CUDA allocation/reservation metrics when applicable. It is not a statistical quality benchmark. Do not use production DB credentials. Stop using this command if cleanup reports a database error.

## Regular operation

After deterministic and smoke checks pass, run the worker in a fourth terminal:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 worker
```

While the AI service is stopped or still loading, published jobs wait in the queue without using up their three attempts, and are indexed once it answers. At every start, and once an hour, the worker also requeues open jobs whose indexing failed earlier.

Optional one-time development catalog reconciliation (stop the separate worker first):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\phase28.ps1 reconcile -DevDatabase
```

Reconciliation queues missing/corrupt/stale vectors and removes embeddings for nonpublic jobs; it can explicitly requeue failed tasks. It processes all eligible tasks in the development catalog. Retries scheduled in the future are handled by the long-running worker. No network inference occurs inside a DB transaction. A task uses a 10-minute lease and bounded retries; newest task ID + content hash + visibility checks prevent superseded writes. Embeddings remain persisted in MySQL after the services restart.

## Marketplace endpoints

All use the existing JWT bearer token. Admin screening also requires an active admin. API docs: `http://127.0.0.1:8000/docs`.

| Method | Path | Request |
|---|---|---|
| GET | `/api/v1/ai/health` | none |
| POST | `/api/v1/ai/search` | JSON `{"query":"paddy harvesting","top_k":5,"wage_type":"daily","min_wage":500}` |
| POST | `/api/v1/ai/recommendations` | JSON `{"top_k":10}` |
| POST | `/api/v1/ai/classify` | JSON `{"title":"Paddy harvesting workers","description":"Harvest rice crops"}` |
| POST | `/api/v1/admin/jobs/{job_id}/screen` | none; pending draft only |
| POST | `/api/v1/ai/voice-search?language=te&top_k=5` | Raw audio bytes, Content-Type `application/octet-stream` (not multipart or JSON) |

Search/feed filters: wage_type, min_wage, category, city, state, latitude, longitude, radius_km, top_k (1–30). Both coordinates required together; radius requires both, minimum wage requires a pay period. Distances are straight-line, not travel distances. Voice uses these as query parameters and supports en/te/hi/auto; explicit te/hi use IndicConformer, auto uses Whisper. Limit 10 MiB and 30 seconds decoded audio. Search/voice success records one event server-side; do not also post a duplicate frontend search interaction for these AI endpoints. Views/clicks/dismissals still use existing engagement APIs.

Results contain nested public `job` records, ranking scores, `count`, `indexed_candidates` and `unindexed_candidates`. These counts describe the input snapshot; concurrent job changes can reduce returned results. A catalog containing eligible jobs without valid vectors reports them as unindexed; do not interpret an empty result with missing vectors as a semantic no-match. The AI API never authoritatively creates jobs or applications. Backend revalidates current visibility, vector presence and content hash after inference.

## Design decisions and limits

- The original E5, BM25, RRF, BGE and occupation functions are reused. E5 uses title + '. ' + description, 256-token encoder limit and original query/passage prefixes. The model contract version names that text/encoder recipe, **not** an immutable upstream model revision. Pin and record actual model revisions before production; rebuild vectors if the recipe or weights change.
- No persistent SQLite mirror. MySQL is authoritative; AI receives bounded per-request snapshots, vector data and minimal event data. Maximum 1,000 jobs matching SQL filters before geographic filtering; larger catalogs return 503 with advice to narrow filters. This exact-scan implementation is for an MVP. No vector database or approximate index yet.
- Recommendation reuses V2/V3 ranking principles with 0.05 category and 0.05 CF weights. Adds a profile-skill query signal of weight 2 (unvalidated tuning choice), reads actual current bookmarks and active applications, maps voice searches to searches, excludes all previously applied jobs and suppresses latest explicit dismissals for 90 days. Own jobs are excluded. Histories for noneligible/unindexed jobs are not used in the supplied snapshot. Peer signals are limited to 100 overlapping active users and 10,000 aggregated strong events, pseudonymized per request, with no peer search queries or identities returned. At least two peers must support a CF vote. This is job-seeker discovery, not employer-side candidate scoring.
- Risk rules use `rule_score / 13`, stored as a five-decimal score, not a fraud probability. The original flag evidence is retained (truncated in persisted reason); unflagged screening does not approve a job. Admin manually invokes screening. Previous manual approval path stays intact for compatibility. Duplicate screening considers up to 100 same-author posts in the previous 30 days; that context is advisory and not independently versioned.
- Classification suggestions do not write categories or publish jobs. Legacy categories are mapped to a proposed marketplace category; `Other` has no automatic mapping. Human confirmation remains necessary before applying category suggestions.
- GPU models load once, Whisper lazy-loads on CPU, and original Indic service is reused. All services bind loopback only. Internal token is for local service isolation, not production network security. No TLS, request rate limits, production monitoring, full request-body middleware, model-revision pinning, robust DB deadlock retry, or retention controls added here. Audio is passed in memory, not persisted by this patch. Search logs can contain user-entered text; production requires appropriate consent/retention/deletion controls.
- No actual GPU inference or local MySQL execution was performed during package creation. New model-free AI tests and backend HTTP/vector tests were run in an isolated environment; all other tests and model quality require the local verification above.
