"""Show where loosely related search results come from, and compare stricter limits.

Changes nothing: real E5 and BGE models, sample jobs held in memory. Stop the
AI service first. Run from the project root:
    .venv/Scripts/python.exe -m job_ai_engine.evaluation.check_search_scores
"""
import sys

LIMITS = (0., .02, .05, .1, .2, .3, .5)  # Share of the best job's score a result must reach.


def run(engine, scorer, k=10):
    from job_ai_engine.evaluation.check_indic_search import CASES, CUTOFF
    from job_ai_engine.evaluation.domain_eval import CASES as ENGLISH_CASES
    from job_ai_engine.search.occupation_search import compatible, normalize, query_variants
    from job_ai_engine.search.rerank_search import RerankedSearch
    searcher = RerankedSearch(engine, scorer, 30)
    jobs = {j['id']: j for j in engine.jobs}
    cache = {}

    def scores(text, role_query):
        if text not in cache:
            cache[text] = {j['id']: j['reranker_score'] for j in searcher.candidates(text)}
        return {i: s for i, s in cache[text].items() if compatible(role_query, jobs[i])}

    def pick(found, limit):
        floor = max(CUTOFF, limit*max(found.values(), default=0))
        return sorted((i for i, s in found.items() if s >= floor), key=lambda i: (-found[i], i))[:k]

    print('\nExtra jobs (score in: old search / English form / original words):')
    telugu_hindi = []
    for query, meaning, wanted, allowed in CASES:
        old_text, variants = normalize(query), query_variants(query)
        old = scores(old_text, old_text)
        parts = [scores(v, variants[0]) for v in variants]
        both = {i: max(p.get(i, 0) for p in parts) for i in set().union(*parts)}
        good = {i for i, j in jobs.items() if j['category'] in allowed}
        telugu_hindi.append((parts[0], both, wanted, good))
        shown = pick(both, 0)
        extras = [i for i in shown if i not in good]
        if extras:
            best = max((both[i] for i in shown if i in good), default=0)
            worst = min((both[i] for i in shown if i in good), default=0)
            print(f'  {meaning} [{variants[0]}] good jobs score {worst:.3f} to {best:.3f}')
        for i in extras:
            cells = ' / '.join(f'{p.get(i, 0):.3f}' for p in [old, *parts])
            print(f'    place {shown.index(i)+1}: {jobs[i]["title"]}  {cells}')

    english = []
    for group, raw, relevant in ENGLISH_CASES:
        if raw.isascii():
            text = normalize(raw)
            found = scores(text, text)
            english.append((found, found, set(relevant), set(relevant)))

    def table(name, rows, column):
        print(f'\n{name}\n  limit | searches missing their job | good jobs shown | extra jobs shown')
        for limit in LIMITS:
            missing = good_count = extra_count = 0
            for row in rows:
                shown = set(pick(row[column], limit))
                missing += bool(row[2]) and not shown & row[2]
                good_count += len(shown & row[3])
                extra_count += len(shown - row[3])
            print(f'  {limit:5.2f} | {missing} | {good_count} | {extra_count}')

    table('Telugu/Hindi, English form + original words (installed now)', telugu_hindi, 1)
    table('Telugu/Hindi, English form only', telugu_hindi, 0)
    # Paddy job 1524 is not in these older labels, so it counts as an extra here.
    table('English searches', english, 1)


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    from job_ai_engine.core.engine import JobEngine
    from job_ai_engine.evaluation.check_indic_search import EXTRA_JOBS, MIN_SIMILARITY, ROOT
    from job_ai_engine.search.rerank_search import RelevanceModel
    print('Loading the AI models...', flush=True)
    engine = JobEngine(':memory:', min_similarity=MIN_SIMILARITY)
    try:
        engine.seed(ROOT / 'data/jobs.json')
        for job in EXTRA_JOBS:
            engine.upsert(job)
        run(engine, RelevanceModel(4))
    finally:
        engine.close()


if __name__ == '__main__':
    main()
