import asyncio
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
import pytest
import httpx
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.core.hardening import RateLimiter, HTTPHardening, visitor_key


def config(**kw):
    return SimpleNamespace(**(dict(HARDEN_RATE_ENABLED=True,RATE_GENERAL=100,RATE_LOGIN=2,
        RATE_REGISTER=2,RATE_REFRESH=2,RATE_ACCOUNT_CODE=2,RATE_SEARCH=2,RATE_VOICE=2,RATE_CLASSIFY=2,
        HTTP_MAX_INFLIGHT=4,AI_MAX_INFLIGHT=1,AI_MAX_WAITING=0,AI_WAIT_SECONDS=5,HTTP_MAX_BODY_BYTES=1024,
        HTTP_BODY_TIMEOUT=.05,HARDEN_HSTS=False)|kw))


def build(**kw):
    app=FastAPI()
    @app.post('/api/v1/auth/login')
    @app.post('/api/v1/ai/voice-search')
    @app.post('/echo')
    async def echo(r:Request):
        return {'length':len(await r.body())}
    @app.get('/error')
    def error():
        raise RuntimeError('private')
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['testserver'])
    app.add_middleware(HTTPHardening,config=config(**kw))
    app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173'],allow_methods=['POST'],allow_headers=['Authorization'])
    return app


def test_sliding_window():
    t=[0]; r=RateLimiter(clock=lambda:t[0]); assert r.allow('a',2)==0
    assert r.allow('a',2)==0; assert r.allow('a',2)==60
    t[0]=60; assert r.allow('a',2)==0


def test_bounded_keys():
    t=[0]; r=RateLimiter(1,lambda:t[0]); assert r.allow('a',1)==0
    assert r.allow('b',1)==60; t[0]=61; assert r.allow('b',1)==0


def test_concurrent_rate_is_atomic():
    r=RateLimiter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        result=list(pool.map(lambda _:r.allow('a',5),range(50)))
    assert result.count(0)==5


def test_login_limit_and_forwarded_header_ignored():
    with TestClient(build()) as c:
        for i in range(2): assert c.post('/api/v1/auth/login').status_code==200
        r=c.post('/api/v1/auth/login',headers={'X-Forwarded-For':'1.2.3.4'})
        assert r.status_code==429 and int(r.headers['retry-after'])>0
        assert r.headers['x-request-id'] and r.headers['cache-control']=='no-store'


def test_general_rate():
    with TestClient(build(RATE_GENERAL=1)) as c:
        assert c.post('/echo').status_code==200
        assert c.post('/api/v1/auth/login').status_code==429


def test_body_bounds_and_voice_exception():
    with TestClient(build()) as c:
        assert c.post('/echo',content=b'x'*1024).json()=={'length':1024}
        assert c.post('/echo',content=b'x'*1025).status_code==413
        assert c.post('/api/v1/ai/voice-search',content=b'x'*1025).status_code==200
        assert c.post('/api/v1/ai/voice-search',content=b'x'*(10*1024*1024+1)).status_code==413


def test_chunked_body_limit():
    with TestClient(build()) as c:
        assert c.post('/echo',content=iter([b'x'*600,b'x'*600])).status_code==413


def test_host_headers_and_error():
    with TestClient(build()) as c:
        r=c.post('/echo'); assert r.headers['x-content-type-options']=='nosniff'
        assert r.headers['x-frame-options']=='DENY' and 'strict-transport-security' not in r.headers
        assert c.post('/echo',headers={'Host':'evil.invalid'}).status_code==400
        err=c.get('/error'); assert err.status_code==500 and 'private' not in err.text
        assert err.headers['x-request-id']!=r.headers['x-request-id']


def test_cors():
    with TestClient(build()) as c:
        headers={'Origin':'http://localhost:5173','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'Authorization'}
        assert c.options('/echo',headers=headers).status_code==200
        assert c.options('/echo',headers=headers|{'Origin':'http://evil.invalid'}).status_code==400
        r=c.post('/echo',headers={'Origin':'http://localhost:5173'},content=b'x'*1025)
        assert r.headers['access-control-allow-origin']=='http://localhost:5173'


def test_timeout():
    async def run():
        messages=[]
        async def send(m): messages.append(m)
        async def receive(): await asyncio.sleep(.2)
        async def downstream(*a): pytest.fail('must not call app')
        await HTTPHardening(downstream,config())({'type':'http','path':'/echo','method':'POST','headers':[]},receive,send)
        assert messages[0]['status']==408
    asyncio.run(run())


def test_ai_concurrency_and_release():
    async def run():
        app=FastAPI(); entered=asyncio.Event(); release=asyncio.Event()
        @app.post('/api/v1/ai/search')
        async def search():
            entered.set(); await release.wait(); return {'ok':True}
        app.add_middleware(HTTPHardening,config=config())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as c:
            first=asyncio.create_task(c.post('/api/v1/ai/search')); await entered.wait()
            try: assert (await c.post('/api/v1/ai/search')).status_code==503
            finally: release.set(); assert (await first).status_code==200
            assert (await c.post('/api/v1/ai/search')).status_code==429 # admission attempts count
    asyncio.run(run())


def ai_queue(count, cancel=(), **kw):
    """Send requests one by one while the only AI place is taken; return statuses and the order served."""
    async def run():
        app=FastAPI(); release=asyncio.Event(); order=[]
        @app.post('/api/v1/ai/search')
        async def search(n:int):
            order.append(n); await release.wait(); return {}
        @app.post('/echo')
        async def echo(): return {}
        guard=HTTPHardening(app,config(RATE_SEARCH=100,**kw))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=guard),base_url='http://testserver') as c:
            calls=[]
            for n in range(count):
                calls.append(asyncio.create_task(c.post('/api/v1/ai/search',params={'n':n})))
                await asyncio.sleep(.02)
            for n in cancel: calls[n].cancel()
            assert (await c.post('/echo')).status_code==200  # The rest of the site is not held up.
            await asyncio.sleep(.1); release.set()
            done=await asyncio.gather(*calls,return_exceptions=True)
            statuses=[None if isinstance(r,BaseException) else r.status_code for r in done]
            assert (guard.active,guard.expensive,len(guard.waiting))==(0,0,0)
            assert (await c.post('/api/v1/ai/search',params={'n':99})).status_code==200
        return statuses,order[:-1]
    return asyncio.run(run())


def test_third_ai_request_waits_its_turn():
    assert ai_queue(4,AI_MAX_INFLIGHT=2,AI_MAX_WAITING=5,HTTP_MAX_INFLIGHT=10)==([200]*4,[0,1,2,3])


def test_ai_line_has_a_limit():
    assert ai_queue(3,AI_MAX_WAITING=1)==([200,200,503],[0,1])


def test_ai_wait_has_a_limit():
    assert ai_queue(2,AI_MAX_WAITING=5,AI_WAIT_SECONDS=.05)==([200,503],[0])


def test_leaving_the_line_does_not_lose_a_place():
    assert ai_queue(3,cancel=[1],AI_MAX_WAITING=5)==([200,None,200],[0,2])


def test_hsts_opt_in():
    with TestClient(build(HARDEN_HSTS=True)) as c:
        assert c.post('/echo').headers['strict-transport-security']=='max-age=31536000'


def scope_for(peer, *values):
    return {'client': (peer, 1), 'headers': [(b'cf-connecting-ip', v) for v in values]}


@pytest.mark.parametrize('peer,values,trust,expected', [
    ('127.0.0.1', [b'203.0.113.9'], True, '203.0.113.9'),
    ('127.0.0.1', [b'203.0.113.9'], False, '127.0.0.1'),
    ('198.51.100.7', [b'203.0.113.9'], True, '198.51.100.7'),
    ('127.0.0.1', [], True, '127.0.0.1'),
    ('127.0.0.1', [b'not-an-ip'], True, '127.0.0.1'),
    ('127.0.0.1', [b'\xff'], True, '127.0.0.1'),
    ('127.0.0.1', [b'203.0.113.9', b'203.0.113.8'], True, '127.0.0.1'),
    ('127.0.0.1', [b'2001:db8:1:2:3::4'], True, '2001:db8:1:2::/64'),
    ('127.0.0.1', [b'::ffff:203.0.113.9'], True, '203.0.113.9'),
])
def test_visitor_key(peer, values, trust, expected):
    assert visitor_key(scope_for(peer, *values), trust) == expected


def test_tunnel_visitors_have_separate_login_limits():
    with TestClient(build(TRUST_CF_CONNECTING_IP=True), client=('127.0.0.1', 5000)) as c:
        def login(ip): return c.post('/api/v1/auth/login', headers={'CF-Connecting-IP': ip}).status_code
        assert [login('203.0.113.1') for _ in range(3)] == [200, 200, 429]
        assert login('203.0.113.2') == 200
