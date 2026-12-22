"""Compare Telugu/Hindi search before and after the native-script fix.

Uses the real E5 and BGE models with sample jobs held in memory. It does not
read or change MySQL, saved jobs or accounts. Stop the AI service first if the
graphics card is short of memory. Run from the project root:
    .venv/Scripts/python.exe -m job_ai_engine.evaluation.check_indic_search

A small hand-written check, not a measure of real-world accuracy.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CUTOFF, MIN_SIMILARITY = .01, .78  # Same values as the live /rank endpoint.
PADDY = 1524
REPORTED = 'వరి కోత పని కావాలి'
EXTRA_JOBS = [dict(id=PADDY, title='Paddy harvesting worker', category='Agriculture',
                   description='Harvest rice crops in the field for 5 days', wage=600, wage_type='daily')]
# query, meaning, job IDs of which at least one must appear, categories that are fine.
# IDs 1-48 are in data/jobs.json. No categories: nothing should appear.
CASES = [
    (REPORTED, 'paddy harvesting', {PADDY}, {'Agriculture'}),
    ('నాకు వరి కోత పని కావాలి', 'paddy harvesting', {PADDY}, {'Agriculture'}),
    ('నాకు వ్యవసాయ పని కావాలి', 'farm work', {1, 2, 3, 4, 36, 39, 45, PADDY}, {'Agriculture'}),
    ('డ్రైవర్ ఉద్యోగం కావాలి', 'driver', {19, 20, 21, 43}, {'Driving', 'Agriculture'}),
    ('ఇల్లు శుభ్రం చేసే పని కావాలి', 'house cleaning', {11, 46}, {'Domestic'}),
    ('వంట పని కావాలి', 'cooking', {24, 25, 44}, {'Cooking'}),
    ('ప్లంబర్ పని కావాలి', 'plumber', {17, 18, 42}, {'Plumbing'}),
    ('సెక్యూరిటీ గార్డ్ ఉద్యోగం కావాలి', 'security guard', {29, 30}, {'Security'}),
    ('मुझे खेती का काम चाहिए', 'farm work', {1, 2, 3, 4, 36, 39, 45, PADDY}, {'Agriculture'}),
    ('धान की कटाई का काम चाहिए', 'paddy harvesting', {PADDY}, {'Agriculture'}),
    ('ड्राइवर की नौकरी चाहिए', 'driver', {19, 20, 21, 43}, {'Driving', 'Agriculture'}),
    ('घर की सफाई का काम चाहिए', 'house cleaning', {11, 46}, {'Domestic'}),
    ('बिजली मिस्त्री का काम चाहिए', 'electrician', {15, 16}, {'Electrical'}),
    ('Vari Kotha Pani Ka Wali', 'paddy harvesting', {PADDY}, {'Agriculture'}),
    ('డాక్టర్ ఉద్యోగం కావాలి', 'doctor', set(), set()),
    ('పైలట్ ఉద్యోగం కావాలి', 'pilot', set(), set()),
    ('वकील की नौकरी चाहिए', 'lawyer', set(), set()),
    ('सॉफ्टवेयर डेवलपर की नौकरी चाहिए', 'software developer', set(), set()),
]


def explain(engine, scorer, query):
    """Say which of the two live filters removes the paddy job for this text."""
    i = engine.ids[PADDY]
    similarity = float(engine.vectors[i] @ engine.encoder.query(query))
    keyword = float(engine.bm25.score(query)[i])
    score = scorer.score(query, [engine.jobs[i]])[0]
    if similarity < MIN_SIMILARITY and keyword <= 0:
        verdict = 'removed by filter 1 (E5 similarity)'
    elif score < CUTOFF:
        verdict = 'removed by filter 2 (BGE relevance)'
    else:
        verdict = 'passes both filters'
    print(f'  {query}\n    E5 {similarity:.4f} (needs {MIN_SIMILARITY}) | shared words {"yes" if keyword > 0 else "no"}'
          f' | BGE {score:.5f} (needs {CUTOFF}) -> {verdict}')


def run(engine, scorer, k=10):
    from job_ai_engine.search.occupation_search import (MIN_SHARE_OF_BEST, normalize, query_variants,
                                                        ranked_candidates, select)
    from job_ai_engine.search.rerank_search import RerankedSearch
    searcher = RerankedSearch(engine, scorer, 30)
    print('\nWhy the paddy job was missing (old query first, then what is searched now):')
    for text in [normalize(REPORTED), *query_variants(REPORTED)]:
        explain(engine, scorer, text)
    print('\nSearches:')
    problems = extras = 0
    for query, meaning, wanted, allowed in CASES:
        old_query, queries = normalize(query), query_variants(query)
        old = select(searcher, searcher.candidates(old_query), old_query, CUTOFF, k)
        new = select(searcher, ranked_candidates(searcher, queries), queries[0], CUTOFF, k, MIN_SHARE_OF_BEST)
        missed = bool(wanted) and not wanted & {j['id'] for j in new}
        unrelated = [j['title'] for j in new if j['category'] not in allowed]
        wrong = missed or (not wanted and bool(new))
        problems += wrong
        extras += len(unrelated)
        print(f'  [{"PROBLEM" if wrong else "OK"}] {query} ({meaning}): '
              f'before {len(old)} jobs, now {len(new)}'
              + (' | EXPECTED JOB STILL MISSING' if missed else '')
              + (f' | also shows: {", ".join(unrelated)}' if unrelated else ''))
    print(f'\nRESULT: {len(CASES)-problems} of {len(CASES)} searches OK. '
          f'{extras} loosely related extra jobs shown in total.')
    return problems


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    from job_ai_engine.core.engine import JobEngine
    from job_ai_engine.search.rerank_search import RelevanceModel
    print('Loading the AI models...', flush=True)
    engine = JobEngine(':memory:', min_similarity=MIN_SIMILARITY)
    try:
        engine.seed(ROOT / 'data/jobs.json')
        for job in EXTRA_JOBS:
            engine.upsert(job)
        problems = run(engine, RelevanceModel(4))
    finally:
        engine.close()
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
