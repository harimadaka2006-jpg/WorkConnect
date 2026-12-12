DOMAIN TRAINING STARTER — synthetic experiment only

Copy prepare_dataset.py, compare_embeddings.py and training_data/ into your existing job_ai_engine folder. No existing files are replaced. All examples are fictional, authored for this exercise, and should be reviewed by a fluent speaker/domain expert. Exact-occupation labels are deliberately stricter than broad job discovery. This is a different corpus from your 48-job catalog, not an independent real-world benchmark.

52 distinct job texts, 78 distinct queries, 744 triplets. Repeated combinations are not independent examples. Train/validation/test are grouped by job family (6/1/1 groups) to prevent exact document and query leakage; this tests transfer to unseen job families, not a representative random split. The training data includes known pilot/tractor problems, so do not present regression scores on those queries as held-out performance. There are no no-match queries in this embedding-only starter.

From your activated environment:
  python compare_embeddings.py --split validation

Optional training experiment using existing finetune.py, with batch size 1 to avoid treating another row's same-role positive as an in-batch negative. This is slower. The explicit hard negative still supplies a learning signal. Training needs datasets and accelerate if not installed. Keep your current production model unchanged.
  python -m pip install datasets accelerate
  python finetune.py training_data/train.jsonl training_data/validation.jsonl --out models/job-e5-pilot --batch 1
  python compare_embeddings.py --split validation --model intfloat/multilingual-e5-small --model models/job-e5-pilot

Only after freezing model/parameters, optionally run the same command with --split test. Do not tune repeatedly on test. These metrics only measure embedding ranking, not the full pipeline. Never replace your working encoder solely on these results; expand the data, use independently labelled real posts and evaluate the full pipeline with no-match cases before deployment. A different encoder requires recalibration and regenerating embeddings.

Optional regenerate:
  python prepare_dataset.py

Dataset generation tested locally. Model evaluation and training not executed here.
