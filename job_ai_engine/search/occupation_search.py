"""Experimental occupation-aware search. Put beside domain_eval.py and rerank_search.py.
Run: python occupation_search.py --evaluate
     python occupation_search.py
No new dependencies or model downloads. No writes to catalog during evaluation.
"""
import argparse
import re
import unicodedata
from pathlib import Path
from job_ai_engine.search.indic_terms import has_indic, to_english, without_request_words

ROOT = Path(__file__).resolve().parents[1]

# Single-pass substitutions: longer phrases win, replacements are never reprocessed.
PHRASES = {
    'vyavasaya': 'agriculture', 'vyavasayam': 'agriculture',
    'vari kota': 'paddy harvesting', 'inti': 'household', 'vanta': 'cooking',
}
# Spellings people type, and what English speech recognition writes when it
# hears Telugu or Hindi ("Vari Kotha Pani Ka Wali"). Whole phrases only:
# "kotha" alone also means "new", and "pani" alone is Hindi for "water".
_KAVALI = ('kavali', 'kaavali', 'kavaali', 'kaavaali', 'kawali', 'kaawali', 'kawaali', 'kavalli',
           'kavale', 'ka wali', 'ka vali', 'kaa wali', 'kaa vali')
_CHAHIYE = ('chahiye', 'chahie', 'chaahiye', 'chaiye', 'chahiya', 'chahiyeh')
PHRASES.update({f'{w} {k}': 'work wanted' for w in ('pani', 'paani', 'panni') for k in _KAVALI})
PHRASES.update({f'{w} {k}': 'job wanted' for w in ('udyogam', 'udyogham', 'job') for k in _KAVALI})
PHRASES.update({f'{w} {c}': 'work wanted' for w in ('kaam', 'kam') for c in _CHAHIYE})
PHRASES.update({f'{w} {c}': 'job wanted' for w in ('naukri', 'nokri', 'naukari', 'job') for c in _CHAHIYE})
PHRASES.update({phrase: english for english, phrases in {
    'paddy harvesting': 'vari kotha|vari kota|vari kotta|vari koata|vari koatha|vari kothalu|vari kotalu|varikota|varikotha|'
                        'vari kose|dhan ki katai|dhaan ki katai|dhan katai|dhaan katai',
    'agriculture': 'vyavasayapu|vyavasayam|vyvasayam|vyavasaayam|vyavasaaya',
    'farming': 'kheti|kheti ka|kheti baadi|kheti badi',
    'farm': 'polam|polam lo',
    'cooking': 'vantha|khana banane|khana banane ka|khana banana|khaana banane|khaana banane ka',
    'house cleaning': 'illu shubram|illu shubhram|illu subhram|ghar ki safai|ghar ki safai ka',
    'gardening': 'thota pani|tota pani',
    'driving': 'gaadi chalane|gaadi chalane ka|gadi chalane|gadi chalane ka',
}.items() for phrase in phrases.split('|')})
_PATTERN = re.compile(r'(?<!\w)(?:' + '|'.join(map(re.escape, sorted(PHRASES, key=len, reverse=True))) + r')(?!\w)')


def normalize(query):
    text = ' '.join(unicodedata.normalize('NFKC', query).casefold().split())
    return _PATTERN.sub(lambda m: PHRASES[m.group()], text)


def query_variants(query):
    """English form first, then the original Telugu/Hindi without "I want" words.

    English finds jobs posted in English; the original keeps finding jobs posted
    in the same language. Queries in Latin script have one variant, as before.
    """
    text = ' '.join(unicodedata.normalize('NFKC', query).casefold().split())
    variants = [normalize(to_english(text))]
    if has_indic(text):
        original = without_request_words(text)
        if original not in variants:
            variants.append(original)
    return variants


def ranked_candidates(searcher, queries, **filters):
    """Score every variant and keep each job's best reranker result."""
    best = {}
    for query in queries:
        for job in searcher.candidates(query, **filters):
            if job['id'] not in best or job['reranker_score'] > best[job['id']]['reranker_score']:
                best[job['id']] = job
    return sorted(best.values(), key=lambda j: (-j['reranker_score'], j['id']))


def _vehicle(names):
    """Ways of saying "drives this vehicle": "car driver", "drive our car", "driver for a car"."""
    words = r'(?:(?:a|an|the|our|my|your|his|her|their|personal|private|family|company|school|college|staff|city|local|passenger|goods|delivery|heavy|light|small|big)\s+){0,3}'
    return rf'\b(?:(?:{names})\s+(?:drivers?|driving)|(?:drive|drives|driving)\s+{words}(?:{names})|drivers?\s+(?:for|of)\s+{words}(?:{names}))\b'


# Small extensible occupation vocabulary. These are role constraints, not a list
# of prohibited searches. Future job postings matching any role can be retrieved.
# Only unambiguous, explicitly recognized role requests activate the constraint.
# Unknown or broad requests continue to use ordinary hybrid retrieval.
ROLE_PATTERNS = {
    'aircraft_pilot': r'\b(?:aircraft|airline|commercial|airplane|aeroplane|helicopter)\s+pilot\b|\bpilot\b',
    'train_driver': r'\b(?:train\s+driver|locomotive\s+(?:driver|operator|engineer)|loco\s+pilot|(?:drive|driving)\s+(?:a\s+)?train)\b',
    'tractor_mechanic': r'\b(?:tractor\s+(?:mechanic|repair(?:er|s)?)|repair(?:ing)?\s+(?:a\s+)?tractors?)\b',
    'tractor_operator': r'\b(?:tractor\s+(?:operator|driver)|(?:operate|operating|drive|driving)\s+(?:a\s+)?(?:farm\s+)?tractor)\b',
    'car_driver': _vehicle(r'cars?|taxi|cab|personal vehicle|private vehicle'),
    'bus_driver': _vehicle(r'bus|minibus') + r'|बस चालक',
    'truck_driver': _vehicle(r'truck|lorry|goods vehicle|goods carrier|tempo|mini ?truck'),
    'van_driver': _vehicle(r'van|tempo|mini ?truck'),
}
COMPILED = {role: re.compile(pattern) for role, pattern in ROLE_PATTERNS.items()}


def roles(text):
    text = to_english(' '.join(unicodedata.normalize('NFKC', text).casefold().split()))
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


ROAD_DRIVERS = {'car_driver', 'bus_driver', 'truck_driver', 'van_driver'}
_DRIVER_TITLE = re.compile(r'\b(?:drivers?|chauffeur|driving\s+(?:job|work))\b')
_OTHER_VEHICLE = re.compile(r'\b(?:auto|autorickshaw|rickshaw|tractor|train|loco|crane|jcb|excavator|forklift|harvester|bike|boat)\b|ఆటో|ऑटो|रिक्शा')


def unspecified_driver(job):
    """A driver job that names no vehicle ("Driver needed") may suit any road driver."""
    title = to_english(' '.join(unicodedata.normalize('NFKC', job.get('title', '')).casefold().split()))
    return bool(_DRIVER_TITLE.search(title)) and not _OTHER_VEHICLE.search(title) and not job_roles(job)


def compatible(query, job):
    requested = query_roles(query)
    return (not requested or bool(requested & job_roles(job))
            or bool(requested & ROAD_DRIVERS) and unspecified_driver(job))


# A result must also reach this share of the best result's reranker score. Chosen
# with evaluation/check_search_scores.py on 49 sample jobs: .02 removed weak extras
# at almost no cost, .05 and above began to hide relevant jobs. Recheck on real jobs.
MIN_SHARE_OF_BEST = .02


def select(searcher, ranked, query, cutoff=.01, k=5, relative_cutoff=0.0):
    # Filter BEFORE taking top K so rejected roles do not consume slots.
    eligible = [job for job in ranked if compatible(query, job)]
    return searcher.select(eligible, cutoff, k, relative_cutoff)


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
