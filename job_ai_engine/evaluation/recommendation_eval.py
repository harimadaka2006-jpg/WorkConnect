"""Diagnostic evaluation of the existing content-based job feed.
Copy beside engine.py, then run: python recommendation_eval.py
Uses an in-memory database, so existing jobs and events are untouched.
"""
from pathlib import Path
from job_ai_engine.core.engine import JobEngine


def evaluate(encoder=None):
    e = JobEngine(':memory:', encoder=encoder)
    checks = []

    def check(label, passed):
        checks.append(bool(passed))
        print(f"{'PASS' if passed else 'FAIL'}: {label}")

    def show(label, user, expected=None, **filters):
        jobs = e.recommend(user, top_k=5, **filters)
        print(f'\n{label}')
        for i, j in enumerate(jobs, 1):
            print(f" {i}. {j['title']} | {j['category']} | score={j['ranking_score']:.5f}")
        if expected:
            hits = sum(j['category'] == expected for j in jobs)
            print(f' Category precision@5 ({expected}): {hits / 5:.2%} ({hits}/5)')
        return jobs

    try:
        e.seed(Path(__file__).resolve().parents[1] / 'data' / 'jobs.json')
        print(f'Device: {e.encoder.device} | Jobs: {len(e.jobs)}')
        cold = show('Cold start', 'new')
        check('Cold start returns open job posts', bool(cold) and all(j['status']=='OPEN' and j['post_type']=='JOB_OPENING' for j in cold))
        profiles = {
            'farm': ('agriculture work', 1, 2, 'Agriculture'),
            'build': ('building construction', 7, 9, 'Construction'),
            'home': ('house cleaning', 11, 14, 'Domestic'),
        }
        feeds = {}
        for user, (query, clicked, saved, category) in profiles.items():
            e.event(user, 'search', query=query)
            e.event(user, 'click', job_id=clicked)
            e.event(user, 'save', job_id=saved)
            feeds[user] = show(f'Personalized feed: {user}', user, category)
        check('Different profiles produce different ordered feeds', len({tuple(j['id'] for j in feed) for feed in feeds.values()}) == len(feeds))
        e.event('farm', 'apply', job_id=1)
        applied = show('After applying to job 1', 'farm', 'Agriculture')
        check('Applied job is excluded', all(j['id'] != 1 for j in applied))
        check('Another user was not affected', [j['id'] for j in e.recommend('build', top_k=5)] == [j['id'] for j in feeds['build']])
        filtered = show('Daily jobs paying at least INR 700', 'farm', wage_type='daily', min_wage=700)
        check('Wage filters are enforced', bool(filtered) and all(j['wage_type']=='daily' and j['wage']>=700 for j in filtered))
        j = dict(e.jobs[e.ids[2]], status='CLOSED')
        e.upsert(j)
        check('Closed job excluded', all(x['id'] != 2 for x in e.recommend('farm', top_k=100)))
        e.reset('farm')
        reset = show('After resetting farming profile', 'farm')
        check('Reset clears personalization', all(j['semantic_similarity'] is None for j in reset))
        check('Reset feed matches a fresh user', [j['id'] for j in reset] == [j['id'] for j in e.recommend('new', top_k=5)])
        print(f'\nFunctional checks: {sum(checks)}/{len(checks)} passed')
        print('Category precision is a synthetic diagnostic, not real user satisfaction.')
        return all(checks)
    finally:
        e.close()


if __name__ == '__main__':
    raise SystemExit(0 if evaluate() else 1)
