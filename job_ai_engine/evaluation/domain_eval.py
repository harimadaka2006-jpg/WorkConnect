"""Run beside engine.py and rerank_search.py. No new model/dependency.
Compares current reranker vs a small Telugu/Hindi transliteration normalizer.
Synthetic diagnostic labels for the original 48-job catalog only.
"""
import argparse
import json
import re
import unicodedata
from pathlib import Path
from job_ai_engine.core.engine import JobEngine
from job_ai_engine.evaluation.evaluate import metrics
from job_ai_engine.search.rerank_search import RelevanceModel, RerankedSearch

ROOT = Path(__file__).resolve().parents[1]

# Conservative phrase replacements; preserve the occupation and other words.
RULES = {
    'pani kavali': 'work wanted',
    'pani kaavali': 'work wanted',
    'kaam chahiye': 'work wanted',
    'naukri chahiye': 'job wanted',
    'vyavasaya pani': 'agriculture work',
    'vyavasayam pani': 'agriculture work',
    'vari kota': 'paddy harvesting',
    'inti pani': 'household work',
    'vanta pani': 'cooking work',
}

def normalize(query):
    query = ' '.join(unicodedata.normalize('NFKC', query).casefold().split())
    for old in sorted(RULES, key=len, reverse=True):
        query = re.sub(r'(?<!\w)' + re.escape(old) + r'(?!\w)', RULES[old], query)
    return query

# Explicitly labelled diagnostic queries. The known failures are regression
# cases, not independent test data. Exact roles use stricter labels.
CASES = [
    ('regression','Pilot', []),
    ('regression','Farming pani kavali', [1,2,3,4,5,6,36,39,45]),
    ('regression','Tractor operator', [3]),
    ('regression','Car driver', [19]),
    ('specific','Aircraft pilot', []),
    ('specific','personal car driving job', [19]),
    ('specific','drive a passenger bus', [43]),
    ('specific','goods truck driving', [21]),
    ('specific','delivery van driver', [20]),
    ('specific','repair tractors', []),
    ('specific','operate a farm tractor', [3]),
    ('specific','harvest rice in a field', [1,5]),
    ('specific','pick tomatoes', [39]),
    ('specific','install floor tiles', [40]),
    ('specific','fix broken electrical sockets', [15,16]),
    ('specific','unblock drainage pipes', [42]),
    ('specific','wash and iron clothes', [12]),
    ('specific','alter garments', [35]),
    ('specific','assemble wooden cupboards', [48]),
    ('specific','monitor warehouse at night', [30]),
    ('specific','repair motorcycles', [34]),
    ('specific','pick fruit from trees', [45]),
    ('mixed','construction pani kavali', [7,8,9,10,37,40,47]),
    ('mixed','cooking pani kaavali', [24,25,26,44]),
    ('mixed','plumbing kaam chahiye', [17,18,42]),
    ('mixed','driving naukri chahiye', [3,19,20,21,43]),
    ('mixed','vyavasaya pani kavali', [1,2,3,4,5,6,36,39,45]),
    ('mixed','vari kota pani kavali', [1,5]),
    ('mixed','inti pani kavali', [11,12,13,14,38,46]),
    ('mixed','vanta pani kavali', [24,25,26,44]),
    ('native','వరి కోత', [1,5]),
    ('native','ఇల్లు శుభ్రం చేసే పని', [11,13,14,38,46]),
    ('native','बस चालक', [43]),
    ('native','घर में खाना बनाना', [24,26]),
    ('unsupported','dentist', []),
    ('unsupported','air traffic controller', []),
    ('unsupported','software tester', []),
    ('unsupported','school teacher', []),
    ('unsupported','lawyer', []),
    ('unsupported','pharmacist', []),
    ('unsupported','train driver', []),
    ('unsupported','ship captain', []),
    ('unsupported','veterinarian', []),
    ('unsupported','graphic designer', []),
    ('unsupported','bank cashier', []),
    ('unsupported','data analyst', []),
]

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--batch-size', type=int, default=4)
    p.add_argument('--k', type=int, default=5)
    p.add_argument('--cutoff', type=float, default=.01)
    p.add_argument('--candidate-threshold', type=float, default=.78)
    a = p.parse_args()
    if a.batch_size < 1 or not 1 <= a.k <= 30 or not 0 <= a.cutoff <= 1 or not 0 <= a.candidate_threshold <= 1:
        p.error('Require batch-size >= 1, 1 <= k <= 30, and thresholds in [0,1]')
    catalog = json.loads((ROOT/'data/jobs.json').read_text(encoding='utf-8'))
    titles = {j['id']:j['title'] for j in catalog}
    if set(titles) != set(range(1,49)) or any(not set(ids) <= set(titles) for _,_,ids in CASES):
        raise ValueError('This diagnostic requires the original 48-job sample dataset.')
    e = JobEngine(':memory:', min_similarity=a.candidate_threshold)
    try:
        e.seed(ROOT/'data/jobs.json')
        s = RerankedSearch(e, RelevanceModel(a.batch_size), 30)
        cache = {}
        reports = {'baseline': [], 'normalized': []}
        for group, query, ids in CASES:
            expected = set(ids)
            for mode, text in [('baseline',query), ('normalized',normalize(query))]:
                if text not in cache:
                    cache[text] = s.candidates(text)
                results = s.select(cache[text],a.cutoff,a.k,0.0)
                actual = [j['id'] for j in results]
                reports[mode].append((group, expected, actual))
                if mode == 'normalized':
                    print(f'{group}: {query} -> {text} | {[titles[i] for i in actual]}')
        print('\nmode/group | positive | negative | P@K | R@K | MRR | NDCG | reject | positive-empty')
        for mode, rows in reports.items():
            for group in ['all','specific','mixed','native','unsupported','regression']:
                selected = [r for r in rows if group == 'all' or r[0] == group]
                pos = [(rel,actual) for _,rel,actual in selected if rel]
                neg = [actual for _,rel,actual in selected if not rel]
                m = [metrics(actual,rel,a.k) for rel,actual in pos]
                avg = [f'{sum(r[key] for r in m)/len(m):.4f}' if m else 'n/a' for key in ('precision','recall','mrr','ndcg')]
                print(f'{mode}/{group} | {len(pos)} | {len(neg)} | '+ ' | '.join(avg)+ f' | {sum(not x for x in neg)}/{len(neg)} | {sum(not x for _,x in pos)}/{len(pos)}')
        print('\nSynthetic diagnostics on the same catalog, not a held-out production benchmark.')
    finally:
        e.close()

if __name__ == '__main__':
    main()
