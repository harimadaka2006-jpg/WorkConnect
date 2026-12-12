"""Experimental feed upgrade. Copy beside engine.py and occupation_search.py.
Run: python feed_v2.py
No database changes: diagnostics use an in-memory database.
"""
import math
import time
from collections import Counter
from pathlib import Path
import numpy as np
from job_ai_engine.core.engine import JobEngine
from job_ai_engine.search.occupation_search import normalize

WEIGHTS = {'search': 1., 'view': .5, 'click': 1.5, 'save': 3., 'apply': 5.}


def recommend_v2(e, user_id, top_k=10, category_weight=.15, **filters):
    """Blend semantic preference with soft category affinity; diversify cold starts.
    Uses the existing engine's eligibility rules and database. No cross-user data.
    """
    if top_k <= 0:
        return []
    if not 0 <= category_weight <= 1:
        raise ValueError('category_weight must be in [0, 1]')
    with e.lock:
        ids, distances = e.eligible(**filters)
        if not len(ids):
            return []
        now = time.time()
        applied = {r[0] for r in e.db.execute(
            "SELECT DISTINCT job_id FROM events WHERE user_id=? AND kind='apply'",
            (user_id,))}
        events = e.db.execute(
            'SELECT kind,job_id,query,ts FROM events WHERE user_id=? '
            'ORDER BY ts DESC,id DESC LIMIT 100', (user_id,)).fetchall()
        seen, vectors, weights, categories = set(), [], [], Counter()
        for kind, jid, query, ts in events:
            if kind not in WEIGHTS:
                continue
            text = normalize(query) if kind == 'search' and query else None
            key = (kind, jid, text)
            if key in seen:
                continue
            seen.add(key)
            weight = WEIGHTS[kind] * math.exp(-max(0, now-ts)/(30*86400))
            if kind == 'search' and text:
                vector = e.encoder.query(text)
            elif jid in e.ids:
                i = e.ids[jid]
                vector = e.vectors[i]
                cat = e.jobs[i].get('category')
                if cat:
                    categories[cat] += weight
            else:
                continue
            vectors.append(vector)
            weights.append(weight)
        profile = None
        if weights and sum(weights) > 1e-8:
            v = np.average(np.asarray(vectors), axis=0, weights=weights)
            norm = np.linalg.norm(v)
            if norm > 1e-8:
                profile = v / norm
        sims = e.vectors @ profile if profile is not None else None
        cat_total = sum(categories.values())
        scores = {}
        for i in ids:
            i = int(i)
            j = e.jobs[i]
            if j['id'] in applied:
                continue
            fresh = math.exp(-max(0, now-j['created_at'])/(14*86400))
            d = distances[i]
            prox = 1/(1+d/10) if d is not None else 0
            if sims is None:
                score = .65*fresh + .35*prox
            else:
                score = .85*float(sims[i]) + .10*prox + .05*fresh
                if cat_total:
                    affinity = categories[j.get('category')]/cat_total
                    score = (1-category_weight)*score + category_weight*affinity
            scores[i] = score
        results, used = [], Counter()
        # Cold start only: penalize repeated categories, not a hard category cap.
        while scores and len(results) < top_k:
            def adjusted(i):
                cat = e.jobs[i].get('category') or 'Other'
                return scores[i] - (.05*used[cat] if sims is None else 0)
            i = min(scores, key=lambda i: (-adjusted(i), e.jobs[i]['id']))
            j = e.result(i, scores.pop(i), distances[i], None if sims is None else sims[i])
            used[j.get('category') or 'Other'] += 1
            results.append(j)
        return results


def evaluate(encoder=None):
    e = JobEngine(':memory:', encoder=encoder)
    checks = []
    def check(label, condition):
        checks.append(bool(condition))
        print(('PASS: ' if condition else 'FAIL: ') + label)
    def ids(jobs): return [j['id'] for j in jobs]
    def show(jobs): return ' | '.join(j['title'] for j in jobs)
    try:
        e.seed(Path(__file__).resolve().parents[1]/'data/jobs.json')
        print(f'Device: {e.encoder.device} | Jobs: {len(e.jobs)}')
        cold = e.recommend('new', top_k=5)
        cold2 = recommend_v2(e, 'new', top_k=5)
        diversity = lambda jobs: len({j.get('category') for j in jobs})
        print(f'Cold-start distinct categories: {diversity(cold)} -> {diversity(cold2)}')
        print('New cold feed:', show(cold2))
        check('Cold start returns eligible jobs', bool(cold2) and all(j['status']=='OPEN' and j['post_type']=='JOB_OPENING' for j in cold2))
        check('Cold-start diversity does not decrease on sample', diversity(cold2)>=diversity(cold))
        profiles = {'farm': ('agriculture work',1,2,'Agriculture'), 'build': ('building construction',7,9,'Construction'), 'home': ('house cleaning',11,14,'Domestic')}
        for user,(query,clicked,saved,cat) in profiles.items():
            e.event(user,'search',query=query)
            e.event(user,'click',job_id=clicked)
            e.event(user,'save',job_id=saved)
            print(f'\n{user} | {cat}')
            for weight in (0., .05, .15, .25):
                jobs = recommend_v2(e,user,top_k=5,category_weight=weight)
                hits = sum(j.get('category')==cat for j in jobs)
                print(f'weight={weight:.2f} category P@5={hits/5:.2%} | {show(jobs)}')
        before = ids(recommend_v2(e,'build',5))
        e.event('farm','apply',job_id=1)
        # Put the apply event outside the recent-100 window.
        for _ in range(105): e.event('farm','view',job_id=2)
        check('Old applied job excluded', 1 not in ids(recommend_v2(e,'farm',100)))
        check('User isolation', before==ids(recommend_v2(e,'build',5)))
        jobs = recommend_v2(e,'farm',5,wage_type='daily',min_wage=700)
        check('Wage filters', bool(jobs) and all(j['wage_type']=='daily' and j['wage']>=700 for j in jobs))
        j = dict(e.jobs[e.ids[2]],status='CLOSED'); e.upsert(j)
        check('Closed jobs excluded', 2 not in ids(recommend_v2(e,'farm',100)))
        e.reset('farm')
        check('Reset restores fresh-user feed', ids(recommend_v2(e,'farm',5))==ids(recommend_v2(e,'fresh',5)))
        print(f'\nFunctional checks: {sum(checks)}/{len(checks)} passed')
        print('Synthetic category diagnostics only; not real recommendation quality.')
        return all(checks)
    finally:
        e.close()

if __name__=='__main__':
    raise SystemExit(0 if evaluate() else 1)
