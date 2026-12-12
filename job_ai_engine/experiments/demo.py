
from pathlib import Path
from job_ai_engine.core.engine import JobEngine

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "storage" / "jobs.db"
DATA_PATH = ROOT / "data" / "jobs.json"

e = JobEngine(str(DB_PATH))

try:
    if not e.jobs:
        e.seed(DATA_PATH)

    print("Device:", e.encoder.device)
    print("Jobs:", len(e.jobs))
    print("Threshold:", e.min_similarity)

    while True:

        query = input("\nSearch (exit to stop): ").strip()

        if query.casefold() == "exit":
            break

        if not query:
            continue

        results = e.search(
            query,
            top_k=5,
            mode="hybrid"
        )

        if not results:
            print("No relevant jobs found.")
            continue

        print(f"\nFound {len(results)} matching jobs")

        for rank, job in enumerate(results, 1):

            print(f"\n{rank}. {job['title']}")
            print("Description:", job["description"])
            print("Category:", job.get("category"))
            print("Wage:", job["wage"], job["wage_type"])
            print("Semantic similarity:", job["semantic_similarity"])
            print("BM25 score:", job["bm25_score"])
            print("Ranking score:", job["ranking_score"])

finally:
    e.close()
