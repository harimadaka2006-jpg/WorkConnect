# Local Work AI Engine

**AI Engine V1 · Unified API v1.2.0 · Local development MVP**

A multilingual AI backend for a local employment marketplace connecting job seekers and employers offering hourly, daily and monthly work in agriculture, construction, domestic services, transport and other occupations. It supports text and voice search, personalized job feeds, category suggestions and suspicious-post screening. Inference runs locally without a hosted AI inference API; initial model downloads require network access.

This repository component is not a complete employment website. The demonstration job posts and coordinates are synthetic, not real vacancies.

## Features

| Component | Implementation |
| --- | --- |
| Multilingual retrieval | `intfloat/multilingual-e5-small` (384-dimensional embeddings), Unicode-aware BM25, hybrid ranking and occupation-aware normalization |
| Reranking | `BAAI/bge-reranker-v2-m3` cross-encoder |
| Recommendations | Content-based preferences, category affinity, cold-start diversity and implicit-feedback collaborative filtering |
| Job classification | Occupation rules with semantic fallback; category suggestions require confirmation |
| Risk screening | Rule-based suspicious-post and duplicate signals; not a trained fraud detector |
| Voice search | Whisper Small for English; AI4Bharat IndicConformer RNNT for selected Telugu and Hindi |
| Storage | SQLite job records, interaction history and application exclusions |
| API | FastAPI on port 8000; separate local IndicConformer HTTP service on port 8001 |

## Architecture

```mermaid
flowchart TD
    U[Future website or mobile client] --> A[Unified FastAPI :8000]
    A --> S[Hybrid search]
    S --> E[E5 embeddings and BM25]
    E --> B[Occupation-aware filtering and reranking]
    A --> R[Personalized recommendation]
    R --> C[Content-based and collaborative signals]
    A --> J[Classification and risk screening]
    A --> V[Voice routing]
    V --> W[Whisper Small]
    V --> I[IndicConformer service :8001]
    W --> S
    I --> S
    A --> D[(SQLite)]
```

Search combines lexical and semantic evidence, including occupation-specific rules, and reranks candidates. Open job posts can be filtered by wage period, minimum wage and geographic radius. Geographic distance is straight-line distance, not driving distance. Ranking scores are not probabilities of eligibility or employment success.

The recommendation feed uses interaction signals such as searches, views, clicks, saves and applications. Collaborative scores contribute with a prototype weight of 0.05. Weak or absent history falls back to cold-start recommendations. Application exclusion is separate from recommendation-history reset. Application events are not a complete employer-facing application workflow.

## Project layout

```text
recomanded_system/
├── .venv/                         # Local Python environment
└── job_ai_engine/
    ├── api/                       # Unified API and legacy API schemas
    ├── classification/            # Occupation classification
    ├── core/                      # Retrieval, indexing, storage logic
    ├── data/                      # Synthetic jobs and evaluation queries
    ├── evaluation/                # Search and recommendation evaluation
    ├── experiments/               # Demos, embedding/voice comparisons, training
    ├── models/                    # Local fine-tuned pilot checkpoints
    ├── moderation/                # Risk screening
    ├── recommendation/            # Feed v2 and v3
    ├── samples/                   # Local audio recordings
    ├── search/                    # Occupation search and reranking
    ├── storage/                   # Local SQLite databases
    ├── tests/                     # Unit and integration tests
    ├── training_data/             # Synthetic grouped JSONL dataset
    ├── voice/                     # Voice client, service and search
    ├── requirements.txt           # Selected pinned dependencies
    ├── requirements-lock.txt      # Main environment snapshot
    ├── requirements-indic-lock.txt # Historical separate environment snapshot
    └── README.md
```

The historical `.indic_venv` is retained locally as a fallback. Both services were successfully exercised in the main `.venv`. Models, database contents, private audio and virtual environments are local assets, not prerequisites to commit to Git.

## Environment and installation

Tested development environment: Windows, Python 3.11.2, NVIDIA GeForce RTX 4050 Laptop GPU (6 GB), PyTorch `2.11.0+cu128`, NumPy `2.4.6`, SentenceTransformers `5.7.0`, Transformers `5.25.1`. The embedding model and reranker used CUDA; IndicConformer ONNX inference used CPU providers.

**For an existing working environment, do not reinstall dependencies unnecessarily.** All commands below assume the repository root (`recomanded_system/`) is the working directory.

For a fresh Windows environment, the following is a proposed reproduction procedure, not yet verified on a clean machine:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install torch==2.11.0+cu128 --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r job_ai_engine/requirements-lock.txt
python -m pip check
python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
```

Use the [official PyTorch installation selector](https://pytorch.org/get-started/locally/) if a different platform or driver requires another wheel. The captured lock is a package snapshot, not a cross-platform, hash-verified lock. A CPU-only installation requires an appropriate CPU wheel and adapted dependency pins; it has not been validated with this lock file.

Models download into the local cache when first loaded. IndicConformer may require Hugging Face account authentication and model access approval. Never commit access tokens. Its model loader uses remote model code; inspect and pin a trusted model revision before production deployment. Model availability, revision and licensing should also be checked before redistribution.

## Start the services

Activate the same main environment in each terminal, and run from the repository root.

**Terminal 1 — regional speech recognition** (required for Telugu and Hindi voice requests):

```powershell
python -m job_ai_engine.voice.indic_service
```

**Terminal 2 — unified API:**

```powershell
python -m uvicorn job_ai_engine.api.unified_api:app --host 127.0.0.1 --port 8000
```

**Terminal 3 — health checks:**

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health
Invoke-RestMethod http://127.0.0.1:8000/health
```

Interactive API documentation: <http://127.0.0.1:8000/docs>. On the tested local database, the unified health response showed 49 jobs, `device: cuda`, `reranker_device: cuda` and `whisper_loaded: False` before the first Whisper request. A fresh database seeded from the original catalog may contain 48 jobs instead. Whisper initializes lazily.

### API overview

Consult `/docs` for the current request and response schemas rather than the legacy API documentation.

| Method and path | Purpose |
| --- | --- |
| `GET /health` | Service readiness and model/device status |
| `POST /search` | Text job search with optional filters |
| `POST /recommend` | Personalized feed |
| `POST /events` | Record explicit user feedback |
| `POST /voice-search` | Uploaded audio to job results |
| `POST /classify` | Category suggestion |
| `POST /risk-check` | Suspicious-post screening |
| `PUT /jobs` | Create or update a job by ID |
| `DELETE /events/{user_id}` | Reset recommendation history; does not remove application exclusions |

Example search request:

```json
{"query":"agriculture work","top_k":5,"wage_type":"daily","min_wage":650}
```

Example recommendation request:

```json
{"user_id":"worker-1","top_k":5}
```

Example feedback request:

```json
{"user_id":"worker-1","kind":"search","query":"farming work"}
```

Use explicit UI fields for wage and location constraints rather than assuming natural-language constraints are extracted automatically. Category and risk signals should be reviewed by a human. Keep the service bound to localhost until authentication and authorization are implemented.

## Evaluation and tests

Run individual modules from the repository root:

```powershell
python -m pytest job_ai_engine/tests/test_engine.py -v
python -m job_ai_engine.evaluation.evaluate
python -m job_ai_engine.evaluation.domain_eval
python -m job_ai_engine.evaluation.recommendation_eval
python -m job_ai_engine.recommendation.feed_v2
python -m job_ai_engine.recommendation.feed_v3
python -m job_ai_engine.classification.classify_v2
python -m job_ai_engine.search.occupation_search --self-test
python -m job_ai_engine.moderation.risk_screen --self-test
python -m job_ai_engine.tests.test_indic_voice --decoder rnnt
```

The voice test requires the local `samples/telugu.m4a` and `samples/hindi.m4a` recordings, or explicit paths supplied with `--telugu` and `--hindi`. Unit tests use a deterministic fake encoder and an in-memory database; they are not a model accuracy benchmark. Search evaluations report precision, recall, MRR and NDCG, with no-match handling evaluated separately where supported.

### Safe integration testing

The integration script writes synthetic interactions and application exclusions. Do not run it against a database containing real user data. It also assumes the existing 49-job demonstration baseline, including job 101 and its Agriculture category.

Stop the unified server before creating a test copy. From the root, in the terminal that will launch Uvicorn:

```powershell
python -c "import sqlite3; s=sqlite3.connect('file:job_ai_engine/storage/unified_jobs.db?mode=ro',uri=True); d=sqlite3.connect('job_ai_engine/storage/regression_test.db'); s.backup(d); d.close(); s.close()"
$env:JOB_DB = (Resolve-Path .\job_ai_engine\storage\regression_test.db).Path
python -m uvicorn job_ai_engine.api.unified_api:app --host 127.0.0.1 --port 8000
```

From another terminal:

```powershell
python -m job_ai_engine.tests.final_api_check
```

Stop and restart Uvicorn in the same server terminal, retaining the `JOB_DB` value and saved test state. Then run:

```powershell
python -m job_ai_engine.tests.final_api_check --after-restart
```

With the IndicConformer service also running:

```powershell
python -m job_ai_engine.tests.final_api_check --voice-only --telugu job_ai_engine/samples/telugu.m4a --hindi job_ai_engine/samples/hindi.m4a --force-language
```

After testing, stop Uvicorn, remove the `JOB_DB` override in its terminal (`Remove-Item Env:JOB_DB -ErrorAction SilentlyContinue`), and discard only the temporary database if it is no longer needed.

### Verified regression results — 13 December 2026

| Test suite | Passed |
| --- | ---: |
| Core engine and legacy API unit tests | 7/7 |
| Unified API functional integration | 10/10 |
| Persistence after restart | 5/5 |
| Selected-language voice-to-search integration | 4/4 |
| **Total** | **26/26** |

The collaborative test reproduced an improvement in vegetable-harvesting rank from 3 to 1, with collaborative score increasing from 0 to 1. Both regional RNNT transcripts matched the references exactly. Each returned four jobs, three of which belonged to Agriculture (75% category precision on these two queries). The tests use selected languages, not automatic language detection. ONNX CPU fallback worked; GPU ONNX execution and timestamp accuracy were not verified.

These are synthetic local functional checks, not 100% AI accuracy or production security validation. The remaining standalone search and recommendation evaluation scores should be recorded again after restructuring before declaring full numerical parity.

## Optional embedding fine-tuning experiment

The synthetic training starter is a separate corpus from the job catalog. It contains 52 jobs, 78 queries and 744 triplets, grouped by occupation family to avoid exact query/document overlap. Triplets are repeated combinations, not 744 independent observations. The embedding-only experiment has no no-match queries.

| Split | Jobs | Queries | Triplets |
| --- | ---: | ---: | ---: |
| Train | 40 | 60 | 600 |
| Validation | 6 | 9 | 72 |
| Test | 6 | 9 | 72 |

The earlier pilot experiment favored the pretrained model over the fine-tuned checkpoint. The pretrained multilingual E5 remains the default; retraining is not required for this MVP. Compare without training:

```powershell
python -m job_ai_engine.experiments.compare_embeddings --split validation --model intfloat/multilingual-e5-small --model job_ai_engine/models/job-e5-pilot
```

The local pilot checkpoint is required for the second model. Do not tune repeatedly on the test split. The fine-tuning CLI requires explicit training and validation paths; use `python -m job_ai_engine.experiments.finetune --help` for options. Future training should use consented, anonymized, independently labelled examples and hard negatives, with safeguards against false negatives and leakage. Do not infer job suitability from protected attributes. Switching encoders requires recalibration and rebuilding embeddings.

## Limitations and next steps

- Synthetic data and small local catalog; real-world accuracy, latency, fairness and scale remain unvalidated.
- Exact vector scanning and SQLite are appropriate for this prototype; benchmark alternative indexing and storage before scaling.
- Regional voice tests cover only two recordings. Dialects, background noise, automatic language detection and broader language coverage need evaluation.
- Rules are not definitive scam or fraud judgments. Add human review and an appeal process.
- The API trusts demo user IDs; production requires authentication, per-resource authorization, input limits, rate limiting, secure storage, consent, retention/deletion controls and monitoring.
- A complete marketplace still needs employer and seeker accounts, job posting and application workflows, UI, deployment and operational testing.
- Fresh environment reconstruction has not been tested. Preserve the working environment and historical dependency snapshot until reproducibility is established.

## Model and technical references

- [Multilingual E5 Small](https://huggingface.co/intfloat/multilingual-e5-small)
- [BGE reranker v2 m3](https://huggingface.co/BAAI/bge-reranker-v2-m3)
- [AI4Bharat IndicConformer](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual)
- [Faster Whisper](https://github.com/SYSTRAN/faster-whisper)
- [PyTorch](https://pytorch.org/get-started/locally/)
- [SentenceTransformers training overview](https://www.sbert.net/docs/sentence_transformer/training_overview.html)
