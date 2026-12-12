"""Final local API smoke checks. Standard library only. Run while Uvicorn is up.
First: python final_api_check.py
After a server restart: python final_api_check.py --after-restart
Optional voice files: --telugu telugu.m4a --hindi hindi.m4a
"""
import argparse
import json
import math
import mimetypes
import uuid
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote

BASE = 'http://127.0.0.1:8000'
STATE = Path(__file__).resolve().with_name('final_api_check_state.json')


def request(path, method='GET', data=None, raw=None, content_type=None):
    if data is not None:
        raw = json.dumps(data).encode('utf-8')
        content_type = 'application/json'
    headers = {'Accept': 'application/json'}
    if content_type:
        headers['Content-Type'] = content_type
    try:
        with urlopen(Request(BASE + path, data=raw, headers=headers, method=method), timeout=180) as r:
            return json.load(r)
    except HTTPError as exc:
        raise RuntimeError(f'{method} {path}: HTTP {exc.code}: {exc.read().decode(errors="replace")}') from exc
    except URLError as exc:
        raise RuntimeError(f'Cannot reach {BASE}. Check that Uvicorn is running: {exc}') from exc


def feed(uid, k=100):
    return request('/recommend', 'POST', {'user_id': uid, 'top_k': k})['jobs']


def event(uid, jid, kind='save'):
    result = request('/events', 'POST', {'user_id': uid, 'kind': kind, 'job_id': jid})
    if result.get('recorded') is not True:
        raise RuntimeError(f'Event not acknowledged: {result}')


def reset(uid):
    return request('/events/' + quote(uid, safe=''), 'DELETE')


def ids(jobs):
    return {j['id'] for j in jobs}


def by_id(jobs, jid):
    return next((j for j in jobs if j['id'] == jid), None)


def rank(jobs, jid):
    return next((i for i, j in enumerate(jobs, 1) if j['id'] == jid), None)


class Checks:
    def __init__(self):
        self.results = []

    def check(self, name, result):
        self.results.append(bool(result))
        print(f'{"PASS" if result else "FAIL"}: {name}', flush=True)

    def summary(self):
        print(f'Functional checks this run: {sum(self.results)}/{len(self.results)} passed.')
        print('Synthetic local integration checks, not production accuracy or security validation.')
        return all(self.results)


def phase_one(c):
    if STATE.exists():
        raise RuntimeError(f'{STATE.name} already exists. Finish --after-restart first; it contains your pending test IDs.')
    h = request('/health')
    print('Health:', h)
    if h.get('status') != 'ok' or not 3 <= h.get('jobs', 0) <= 100:
        raise RuntimeError('Expected healthy sample catalog of 3 to 100 jobs for exhaustive exclusion testing.')
    prefix = 'final_test_' + uuid.uuid4().hex[:12]
    state = {k: prefix + '_' + k for k in ('target', 'peer1', 'peer2', 'applicant', 'control')}
    state['job_count'] = h['jobs']
    # Save IDs before writing any events, allowing recovery if the run is interrupted.
    STATE.write_text(json.dumps(state, indent=2), encoding='utf-8')
    t, p1, p2, a, ctrl = (state[k] for k in ('target', 'peer1', 'peer2', 'applicant', 'control'))
    baseline = feed(ctrl)
    if not {1, 2, 39, 101}.issubset(ids(baseline)):
        raise RuntimeError('Expected open sample jobs 1, 2, 39 and newly created job 101. Verify catalog before continuing.')
    c.check('Fresh control feed includes job 2', 2 in ids(baseline))
    c.check('Job 101 category is Agriculture', by_id(baseline, 101)['category'] == 'Agriculture')
    event(a, 2, 'apply')
    c.check('Application removes job 2 from applicant feed', 2 not in ids(feed(a)))
    c.check('Job 2 remains available to another user', 2 in ids(feed(ctrl)))
    response = reset(a)
    after_reset = feed(a)
    c.check('Reset acknowledged', response.get('reset') is True)
    c.check('Reset restores cold start', bool(after_reset) and all(j['semantic_similarity'] is None for j in after_reset))
    c.check('Application exclusion survives reset', 2 not in ids(after_reset) and ids(after_reset) == ids(baseline) - {2})
    for jid in (1, 2):
        event(t, jid)
    before = feed(t)
    for peer in (p1, p2):
        for jid in (1, 2):
            event(peer, jid)
        event(peer, 39, 'apply')
    after = feed(t)
    b, v = by_id(before, 39), by_id(after, 39)
    print('Vegetable harvesting rank before:', rank(before, 39), '| after:', rank(after, 39))
    print('Collaborative score before:', None if b is None else b.get('collaborative_score', 0),
          '| after:', None if v is None else v.get('collaborative_score'))
    c.check('Peer-supported job receives a positive collaborative score', bool(v and v.get('collaborative_score', 0) > 0))
    c.check('Hybrid ranking uses 0.05 collaborative weight', bool(v and 'content_score' in v and 'collaborative_score' in v and math.isclose(v['ranking_score'], .95*v['content_score'] + .05*v['collaborative_score'], abs_tol=2e-6)))
    c.check('Already interacted jobs have zero collaborative vote', all(by_id(after, j) is not None and by_id(after, j).get('collaborative_score') == 0 for j in (1, 2)))
    state['ready'] = True
    STATE.write_text(json.dumps(state, indent=2), encoding='utf-8')
    print('State saved. Stop Uvicorn with Ctrl+C, restart it, then run --after-restart.')


def phase_two(c):
    if not STATE.exists():
        raise RuntimeError('Run the first phase before --after-restart.')
    s = json.loads(STATE.read_text(encoding='utf-8'))
    if not s.get('ready'):
        raise RuntimeError('First phase did not finish. Inspect the saved test IDs before retrying.')
    h = request('/health')
    print('Health after restart:', h)
    c.check('Catalog size unchanged', h['jobs'] == s['job_count'])
    found = request('/search', 'POST', {'query': 'banana harvesting', 'top_k': 5})['jobs']
    new_job = by_id(found, 101)
    c.check('New job 101 and its corrected category persisted', bool(new_job and new_job['category'] == 'Agriculture'))
    a, ctrl, t = (s[k] for k in ('applicant', 'control', 'target'))
    applicant, control = feed(a), feed(ctrl)
    c.check('Application exclusion persisted', 2 in ids(control) and ids(applicant) == ids(control) - {2})
    c.check('Reset persisted', bool(applicant) and all(j['semantic_similarity'] is None for j in applicant))
    j = by_id(feed(t), 39)
    c.check('Cross-user interaction history persisted', bool(j and j.get('semantic_similarity') is not None and j.get('collaborative_score', 0) > 0))
    if all(c.results):
        for key in ('target', 'peer1', 'peer2', 'applicant', 'control'):
            reset(s[key])
        STATE.unlink()
        print('Synthetic users\' recommendation histories reset; their application exclusions intentionally remain.')
    else:
        print('State kept for investigation; synthetic test histories not reset.')


def voice(c, lang, filename, force_language=False):
    file = Path(filename)
    audio = file.read_bytes()
    if not audio or len(audio) > 10 * 1024 * 1024:
        raise RuntimeError(f'{file}: expected nonempty audio no larger than 10 MiB.')
    boundary = '----jobai' + uuid.uuid4().hex
    content_type = mimetypes.guess_type(file.name)[0] or 'application/octet-stream'
    parts = []
    for key, value in [('language', lang if force_language else 'auto'), ('top_k', '5')]:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="audio"; filename="recording{file.suffix}"\r\nContent-Type: {content_type}\r\n\r\n'.encode() + audio + b'\r\n')
    parts.append(f'--{boundary}--\r\n'.encode())
    r = request('/voice-search', 'POST', raw=b''.join(parts), content_type=f'multipart/form-data; boundary={boundary}')
    print(f'{lang} transcript:', r['transcript'], '| language:', r['language'])
    print('Results:', [(j['id'], j['title'], j['category']) for j in r['jobs']])
    c.check(f'{lang} ' + ('selected-language response (not auto detection)' if force_language else 'language detection'), r['language'] == lang)
    c.check(f'{lang} agriculture retrieval', any(j['category'] == 'Agriculture' for j in r['jobs']))
    print('Manually verify that the transcript matches what you actually said.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--after-restart', action='store_true')
    p.add_argument('--voice-only', action='store_true')
    p.add_argument('--force-language', action='store_true', help='Use the supplied audio language instead of auto detection')
    p.add_argument('--telugu')
    p.add_argument('--hindi')
    args = p.parse_args()
    c = Checks()
    try:
        if args.voice_only and not (args.telugu or args.hindi):
            p.error('--voice-only requires an audio path')
        if not args.voice_only:
            (phase_two if args.after_restart else phase_one)(c)
        for lang, file in [('te', args.telugu), ('hi', args.hindi)]:
            if file:
                voice(c, lang, file, args.force_language)
        return 0 if c.summary() else 1
    except (RuntimeError, OSError, KeyError, ValueError) as exc:
        print('ERROR:', exc)
        c.summary()
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
