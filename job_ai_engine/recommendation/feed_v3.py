"""Small-catalog user-user collaborative filtering + feed_v2.
Run python feed_v3.py. Diagnostics use an in-memory database.
"""
import math
import time
from collections import defaultdict, Counter
from pathlib import Path
from job_ai_engine.core.engine import JobEngine
from job_ai_engine.recommendation.feed_v2 import recommend_v2

# Strong implicit feedback only; searches and passive views remain content signals.
WEIGHT = {'click': 1.5, 'save': 3.0, 'apply': 5.0}


def collaborative_scores(e, user_id, now=None, min_overlap=2, neighbors=20):
    """Return normalized neighbor votes for unseen jobs. No user IDs are returned.
    Intended for small catalogs; scans the last 90 days of interaction events.
    """
    now = time.time() if now is None else now
    profiles = defaultdict(dict)
    with e.lock:
        rows = e.db.execute("SELECT user_id,job_id,kind,ts FROM events "
                            "WHERE kind IN ('click','save','apply') AND ts>=?",
                            (now-90*86400,)).fetchall()
        for uid, jid, kind, ts in rows:
            if jid not in e.ids:
                continue
            weight = WEIGHT[kind]*math.exp(-max(0,now-ts)/(30*86400))
            # Repeated events for one job cannot inflate its contribution.
            profiles[uid][jid] = max(profiles[uid].get(jid,0),weight)
    target = profiles.get(user_id,{})
    if len(target)<min_overlap:
        return {}
    norm = math.sqrt(sum(v*v for v in target.values()))
    similar = []
    for uid,p in profiles.items():
        if uid==user_id:
            continue
        overlap = target.keys() & p.keys()
        if len(overlap)<min_overlap:
            continue
        denom = norm*math.sqrt(sum(v*v for v in p.values()))
        sim = sum(target[j]*p[j] for j in overlap)/denom
        # Shrink similarity for sparse overlap.
        sim *= len(overlap)/(len(overlap)+2)
        if sim>0:
            similar.append((sim,uid,p))
    votes = defaultdict(float)
    support = Counter()
    selected = sorted(similar,key=lambda t:(-t[0],t[1]))[:neighbors]
    total = sum(s for s,_,_ in selected)
    if not total:
        return {}
    for sim,_,p in selected:
        for jid,w in p.items():
            if jid not in target:
                votes[jid] += sim*w/5.0
                support[jid] += 1
    # Require independent support from at least two neighbors.
    return {jid: min(1.,v/total) for jid,v in votes.items() if support[jid]>=2}


def recommend_v3(e,user_id,top_k=10,category_weight=.05,cf_weight=.10,**filters):
    if not 0<=cf_weight<=1:
        raise ValueError('cf_weight must be in [0,1]')
    if top_k<=0:
        return []
    with e.lock:
        votes=collaborative_scores(e,user_id) if cf_weight else {}
        if not votes:
            return recommend_v2(e,user_id,top_k,category_weight=category_weight,**filters)
        # Score only eligible, unapplied jobs via existing V2; no second model.
        candidates=recommend_v2(e,user_id,len(e.jobs),category_weight=category_weight,**filters)
        if not any(j['id'] in votes for j in candidates):
            return candidates[:top_k]
        for j in candidates:
            base=j['ranking_score']
            cf=votes.get(j['id'],0.)
            j['content_score']=base
            j['collaborative_score']=round(cf,6)
            j['ranking_score']=round((1-cf_weight)*base+cf_weight*cf,6)
        return sorted(candidates,key=lambda j:(-j['ranking_score'],j['id']))[:top_k]


def evaluate(encoder=None):
    e=JobEngine(':memory:',encoder=encoder)
    checks=[]
    def check(label,condition):
        checks.append(bool(condition)); print(('PASS: ' if condition else 'FAIL: ')+label)
    def ids(js): return [j['id'] for j in js]
    try:
        e.seed(Path(__file__).resolve().parents[1]/'data/jobs.json')
        print(f'Device: {e.encoder.device} | Jobs: {len(e.jobs)}')
        # Target's held-out job 39 is never logged for the target before evaluation.
        # Other simulated users supply overlapping histories and independent votes.
        for jid in (1,2): e.event('target','save',job_id=jid)
        for uid in ('peer-a','peer-b','peer-c'):
            for jid in (1,2): e.event(uid,'save',job_id=jid)
            e.event(uid,'apply',job_id=39)
        for jid in (7,9,12): e.event('unrelated','save',job_id=jid)
        votes=collaborative_scores(e,'target')
        check('Unseen peer-supported job receives a vote',votes.get(39,0)>0)
        check('Unrelated user history gives no vote',not any(j in votes for j in (7,9,12)))
        check('Previously interacted jobs not voted for',not any(j in votes for j in (1,2)))
        check('Cold start falls back to V2',ids(recommend_v3(e,'new',5))==ids(recommend_v2(e,'new',5,category_weight=.05)))
        e.event('sparse','save',job_id=1)
        check('Sparse user falls back to V2',ids(recommend_v3(e,'sparse',5))==ids(recommend_v2(e,'sparse',5,category_weight=.05)))
        e.event('peer-a','apply',job_id=4)
        check('Single-neighbor candidate is suppressed',4 not in collaborative_scores(e,'target'))
        print('\nIllustrative held-out job: 39 (Vegetable harvesting)')
        for w in (0.,.05,.10,.20,.30):
            feed=recommend_v3(e,'target',5,cf_weight=w)
            result=ids(feed); rank=result.index(39)+1 if 39 in result else None
            print(f'CF weight={w:.2f} | held-out rank={rank} | '+ ' | '.join(j['title'] for j in feed))
        # Hard filters still apply after collaboration.
        jobs=recommend_v3(e,'target',48,wage_type='daily',min_wage=700)
        check('Wage filter preserved',bool(jobs) and all(j['wage_type']=='daily' and j['wage']>=700 for j in jobs))
        e.event('target','apply',job_id=39)
        check('Applied job excluded',39 not in ids(recommend_v3(e,'target',48)))
        e.upsert(dict(e.jobs[e.ids[2]],status='CLOSED'))
        check('Closed job excluded',2 not in ids(recommend_v3(e,'target',48)))
        e.reset('target')
        check('Reset removes target collaborative profile',not collaborative_scores(e,'target'))
        print(f'\nFunctional checks: {sum(checks)}/{len(checks)} passed')
        print('Synthetic demonstration only; not an independent recommendation benchmark.')
        return all(checks)
    finally:
        e.close()

if __name__=='__main__':
    raise SystemExit(0 if evaluate() else 1)
