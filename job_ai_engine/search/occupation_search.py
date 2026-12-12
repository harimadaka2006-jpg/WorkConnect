"""Experimental occupation-aware search. Put beside domain_eval.py and rerank_search.py.
Run: python occupation_search.py --evaluate
     python occupation_search.py
No new dependencies or model downloads. No writes to catalog during evaluation.
"""
import argparse
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Single-pass substitutions: longer phrases win, replacements are never reprocessed.
PHRASES = {
    'pani kavali': 'work wanted', 'pani kaavali': 'work wanted',
    'kaam chahiye': 'work wanted', 'naukri chahiye': 'job wanted',
    'vyavasaya': 'agriculture', 'vyavasayam': 'agriculture',
    'vari kota': 'paddy harvesting', 'inti': 'household', 'vanta': 'cooking',
}
_PATTERN = re.compile(r'(?<!\w)(?:' + '|'.join(map(re.escape, sorted(PHRASES, key=len, reverse=True))) + r')(?!\w)')


def normalize(query):
    text = ' '.join(unicodedata.normalize('NFKC', query).casefold().split())
    return _PATTERN.sub(lambda m: PHRASES[m.group()], text)


# Small extensible occupation vocabulary. These are role constraints, not a list
# of prohibited searches. Future job postings matching any role can be retrieved.
# Only unambiguous, explicitly recognized role requests activate the constraint.
# Unknown or broad requests continue to use ordinary hybrid retrieval.
ROLE_PATTERNS = {
    'aircraft_pilot': r'\b(?:aircraft|airline|commercial|airplane|aeroplane|helicopter)\s+pilot\b|\bpilot\b',
    'train_driver': r'\b(?:train\s+driver|locomotive\s+(?:driver|operator|engineer)|loco\s+pilot|(?:drive|driving)\s+(?:a\s+)?train)\b',
    'tractor_mechanic': r'\b(?:tractor\s+(?:mechanic|repair(?:er|s)?)|repair(?:ing)?\s+(?:a\s+)?tractors?)\b',
    'tractor_operator': r'\b(?:tractor\s+(?:operator|driver)|(?:operate|operating|drive|driving)\s+(?:a\s+)?(?:farm\s+)?tractor)\b',
    'car_driver': r'\b(?:car\s+(?:driver|driving)|(?:drive|driving)\s+(?:a\s+)?(?:personal\s+)?(?:car|personal vehicle)|driver\s+for\s+(?:a\s+)?personal vehicle)\b',
    'bus_driver': r'\b(?:bus\s+(?:driver|driving)|(?:drive|driving)\s+(?:a\s+)?(?:local\s+)?(?:passenger\s+)?bus)\b|बस चालक',
    'truck_driver': r'\b(?:truck\s+(?:driver|driving)|(?:drive|driving)\s+(?:a\s+)?(?:goods\s+)?truck)\b',
    'van_driver': r'\b(?:van\s+(?:driver|driving)|(?:drive|driving)\s+(?:a\s+)?(?:delivery\s+)?van)\b',
}
COMPILED = {role: re.compile(pattern) for role, pattern in ROLE_PATTERNS.items()}


def roles(text):
    text = ' '.join(unicodedata.normalize('NFKC', text).casefold().split())
    found = {role for role, pattern in COMPILED.items() if pattern.search(text)}
    # Loco pilot is a train occupation, not an aircraft occupation.
    if 'train_driver' in found and re.search(r'\bloco\s+pilot\b', text):
        found.discard('aircraft_pilot')
    return found


def query_roles(query):
    # Avoid imposing a single role on explicit alternatives, exclusions or unclear
    # multi-role queries. This is a baseline heuristic, not full intent parsing.
    if re.search(r'\b(?:not|except|without|or|versus|vs|and)\b', query.casefold()):
        return set()
    found = roles(query)
    return found if len(found) == 1 else set()


def job_roles(job):
    # Prefer occupation evidence in the title; otherwise use description.
    # A production system should use employer-confirmed occupation IDs instead.
    return roles(job.get('title', '')) or roles(job.get('description', ''))


def compatible(query, job):
    requested = query_roles(query)
    return not requested or bool(requested & job_roles(job))


def select(searcher, ranked, query, cutoff=.01, k=5):
    # Filter BEFORE taking top K so rejected roles do not consume slots.
    eligible = [job for job in ranked if compatible(query, job)]
    return searcher.select(eligible, cutoff, k, 0.0)


def evaluate(searcher, cutoff, k):
    from job_ai_engine.evaluation.domain_eval import CASES, normalize as old_normalize
    from job_ai_engine.evaluation.evaluate import metrics
    cases = CASES
    cache = {}
    reports = {mode: [] for mode in ('old_normalized', 'new_normalized', 'occupation_aware')}
    for group, raw, ids in cases:
        expected = set(ids)
        for mode, q in [('old_normalized', old_normalize(raw)),
                        ('new_normalized', normalize(raw)),
                        ('occupation_aware', normalize(raw))]:
            if q not in cache:
                cache[q] = searcher.candidates(q)
            ranked = cache[q]
            result = (select(searcher, ranked, q, cutoff, k) if mode == 'occupation_aware'
                      else searcher.select(ranked, cutoff, k, 0.0))
            actual = [j['id'] for j in result]
            reports[mode].append((group, expected, actual))
            if mode == 'occupation_aware':
                print(f'{raw} -> {q} | role={sorted(query_roles(q))} | {[j["title"] for j in result]}')
    print('\nmode/group | P@K | R@K | MRR | NDCG | reject | positive-empty | positive-no-hit')
    for mode, rows in reports.items():
        for group in ('all', 'specific', 'mixed', 'native', 'unsupported', 'regression'):
            selected = [r for r in rows if group == 'all' or group == r[0]]
            positives = [(rel, actual) for _, rel, actual in selected if rel]
            negatives = [actual for _, rel, actual in selected if not rel]
            ms = [metrics(actual, rel, k) for rel, actual in positives]
            avgs = [f'{sum(r[m] for r in ms)/len(ms):.4f}' if ms else 'n/a'
                    for m in ('precision','recall','mrr','ndcg')]
            print(f'{mode}/{group} | ' + ' | '.join(avgs) +
                  f' | {sum(not x for x in negatives)}/{len(negatives)}'
                  f' | {sum(not x for _, x in positives)}/{len(positives)}'
                  f' | {sum(not (rel & set(x)) for rel, x in positives)}/{len(positives)}')
    print('\nRegression diagnostics only: rules were informed by these cases.')


def self_test():
    assert normalize('vyavasaya pani kavali') == 'agriculture work wanted'
    assert normalize('Vanta pani kavali') == 'cooking work wanted'
    assert normalize('inti pani kavali') == 'household work wanted'
    assert normalize('Farming pani kaavali') == 'farming work wanted'
    assert not compatible('pilot', {'title': 'Car driver'})
    assert compatible('pilot', {'title': 'Aircraft pilot'})
    assert not compatible('train driver', {'title': 'Car driver'})
    assert compatible('train driver', {'title': 'Loco pilot'})
    assert not compatible('repair tractors', {'title': 'Tractor operator'})
    assert compatible('repair tractors', {'title': 'Tractor mechanic'})
    assert not compatible('tractor operator', {'title': 'Truck driver'})
    assert compatible('tractor operator', {'title': 'Tractor operator'})
    assert compatible('agriculture work', {'title': 'Crop planting'})
    assert compatible('car driver or bus driver', {'title': 'Bus driver'})
    assert compatible('बस चालक', {'title': 'Bus driver'})
    print('15 rule assertions passed (no AI model inference).')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--evaluate', action='store_true')
    p.add_argument('--self-test', action='store_true')
    p.add_argument('--batch-size', type=int, default=4)
    p.add_argument('--cutoff', type=float, default=.01)
    p.add_argument('--k', type=int, default=5)
    a = p.parse_args()
    if a.self_test:
        self_test()
        return
    if not 1 <= a.k <= 30 or a.batch_size < 1 or not 0 <= a.cutoff <= 1:
        p.error('Require 1 <= k <= 30, batch-size >= 1, cutoff in [0,1]')
    from job_ai_engine.core.engine import JobEngine
    from job_ai_engine.search.rerank_search import RelevanceModel, RerankedSearch
    e = JobEngine(
        ':memory:' if a.evaluate else str(ROOT / 'storage' / 'jobs.db'),
        min_similarity=.78
    )
    try:
        if not e.jobs:
            e.seed(ROOT / 'data/jobs.json')
        if a.evaluate:
            from job_ai_engine.evaluation.domain_eval import CASES
            if {j['id'] for j in e.jobs} != set(range(1,49)):
                raise ValueError('Evaluation requires original 48-job catalog')
        s = RerankedSearch(e, RelevanceModel(a.batch_size), 30)
        if a.evaluate:
            evaluate(s, a.cutoff, a.k)
            return
        while True:
            raw = input('\nSearch (exit to stop): ').strip()
            if raw.casefold() == 'exit':
                break
            if not raw:
                continue
            q = normalize(raw)
            ranked = s.candidates(q)
            results = select(s, ranked, q, a.cutoff, a.k)
            print('Normalized:', q, '| role:', sorted(query_roles(q)))
            if not results:
                print('No relevant jobs found.')
            for j in results:
                print(f'{j["title"]} | {j["wage"]}/{j["wage_type"]} | BGE={j["reranker_score"]:.5f}')
    finally:
        e.close()


if __name__ == '__main__':
    main()
