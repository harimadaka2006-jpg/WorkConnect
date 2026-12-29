"""Single-process HTTP admission controls; no external service required."""
import asyncio
import ipaddress
import json
import logging
import math
import re
import threading
import time
from collections import deque
from uuid import uuid4

logger = logging.getLogger('marketplace.http')


class RateLimiter:
    """Exact sliding window, bounded key storage; fail closed when full."""
    def __init__(self, max_keys=10000, clock=time.monotonic):
        self.max_keys = max_keys
        self.clock = clock
        self.buckets = {}
        self.lock = threading.Lock()

    def allow(self, key, limit):
        now = self.clock()
        with self.lock:
            bucket = self.buckets.get(key)
            if bucket is None:
                if len(self.buckets) >= self.max_keys:
                    self.buckets = {k: v for k, v in self.buckets.items() if v and v[-1] > now - 60}
                if len(self.buckets) >= self.max_keys:
                    return 60
                bucket = self.buckets.setdefault(key, deque())
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= limit:
                return max(1, math.ceil(60 - (now - bucket[0])))
            bucket.append(now)
            return 0


def visitor_key(scope, trust_cloudflare=False):
    """Address used for rate limits: the ASGI peer, or the visitor named by a local tunnel.

    CF-Connecting-IP counts only when it is enabled and the peer is this computer.
    IPv6 visitors are grouped by /64, the block a single connection usually owns.
    """
    peer = (scope.get('client') or ('unknown', 0))[0]
    if not trust_cloudflare:
        return peer
    try:
        if not ipaddress.ip_address(peer).is_loopback:
            return peer
        values = [v for k, v in scope.get('headers', []) if k.lower() == b'cf-connecting-ip']
        if len(values) != 1:
            return peer
        address = ipaddress.ip_address(values[0].decode('ascii').strip())
    except ValueError:
        return peer
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((int(address), 64), strict=False))
    return str(address)


class HTTPHardening:
    def __init__(self, app, config):
        self.app = app
        self.config = config
        self.rate = RateLimiter()
        self.lock = threading.Lock()
        self.active = 0
        self.expensive = 0
        self.waiting = deque()  # AI requests in line, oldest first.

    def policy(self, path, method):
        p = path.rstrip('/')
        c = self.config
        rates = {'/api/v1/auth/login': c.RATE_LOGIN, '/api/v1/auth/register': c.RATE_REGISTER,
                 **{f'/api/v1/auth/{name}': c.RATE_ACCOUNT_CODE for name in (
                     'forgot-password', 'reset-password', 'email-verification/send',
                     'email-verification/confirm', 'email-verification/change-email')},
                 '/api/v1/auth/refresh': c.RATE_REFRESH, '/api/v1/ai/search': c.RATE_SEARCH,
                 '/api/v1/ai/voice-search': c.RATE_VOICE, '/api/v1/ai/recommendations': c.RATE_SEARCH,
                 '/api/v1/ai/classify': c.RATE_CLASSIFY}
        if method == 'POST' and re.fullmatch(r'/api/v1/admin/jobs/[^/]+/screen', p):
            return 'screen', c.RATE_CLASSIFY, True
        return (p, rates[p], p.startswith('/api/v1/ai/')) if method == 'POST' and p in rates else ('general', c.RATE_GENERAL, p.startswith('/api/v1/ai/'))

    async def enter_ai(self):
        """Take an AI place, waiting in line for one if needed. False means still busy."""
        with self.lock:
            if self.expensive < self.config.AI_MAX_INFLIGHT:
                self.expensive += 1
                return True
            if len(self.waiting) >= self.config.AI_MAX_WAITING:
                return False
            turn = asyncio.get_running_loop().create_future()
            self.waiting.append(turn)
        try:
            await asyncio.wait({turn}, timeout=self.config.AI_WAIT_SECONDS)
        except asyncio.CancelledError:
            if turn.done():
                self.leave_ai()
            else:
                self.waiting.remove(turn)
            raise
        if turn.done():
            return True
        self.waiting.remove(turn)
        return False

    def leave_ai(self):
        """Hand the place straight to the next in line, so nobody can jump the queue."""
        with self.lock:
            if self.waiting:
                self.waiting.popleft().set_result(None)
            else:
                self.expensive -= 1

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        c = self.config
        start = time.monotonic()
        rid = uuid4().hex
        scope.setdefault('state', {})['request_id'] = rid
        path = scope['path']
        method = scope['method']
        bucket, limit, expensive = self.policy(path, method)
        status = 500
        started = False
        admitted = False
        ai_admitted = False

        async def wrapped_send(message):
            nonlocal status, started
            if message['type'] == 'http.response.start':
                started = True
                status = message['status']
                headers = list(message.get('headers', []))
                extra = {b'x-request-id': rid.encode(), b'x-content-type-options': b'nosniff',
                         b'x-frame-options': b'DENY', b'referrer-policy': b'no-referrer',
                         b'cache-control': b'no-store'}
                if c.HARDEN_HSTS:
                    extra[b'strict-transport-security'] = b'max-age=31536000'
                message = dict(message, headers=[(k,v) for k,v in headers if k.lower() not in extra] + list(extra.items()))
            await send(message)

        async def reject(code, detail, retry=None):
            body = json.dumps({'detail': detail}).encode()
            h = [(b'content-type', b'application/json'), (b'content-length', str(len(body)).encode())]
            if retry is not None:
                h.append((b'retry-after', str(retry).encode()))
            await wrapped_send({'type':'http.response.start','status':code,'headers':h})
            await wrapped_send({'type':'http.response.body','body':body})

        try:
            if c.HARDEN_RATE_ENABLED and method != 'OPTIONS':
                # Launcher disables X-Forwarded-For; see visitor_key for the tunnel case.
                ip = visitor_key(scope, getattr(c, 'TRUST_CF_CONNECTING_IP', False))
                retry = self.rate.allow((ip, 'all'), c.RATE_GENERAL)
                if not retry and bucket != 'general':
                    retry = self.rate.allow((ip, bucket), limit)
                if retry:
                    return await reject(429, 'Too many requests', retry)
            with self.lock:
                if self.active < c.HTTP_MAX_INFLIGHT:
                    self.active += 1
                    admitted = True
            if admitted and expensive:
                ai_admitted = await self.enter_ai()
            if not admitted or (expensive and not ai_admitted):
                return await reject(503, 'Service busy; retry later', 2)
            max_body = 10 * 1024 * 1024 if path.rstrip('/') == '/api/v1/ai/voice-search' else c.HTTP_MAX_BODY_BYTES
            lengths = [v for k,v in scope.get('headers', []) if k.lower() == b'content-length']
            if lengths:
                if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 20:
                    return await reject(400, 'Invalid content length')
                if int(lengths[0]) > max_body:
                    return await reject(413, 'Request body too large')
            payload = bytearray()
            deadline = time.monotonic() + c.HTTP_BODY_TIMEOUT
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return await reject(408, 'Request body timeout')
                try:
                    msg = await asyncio.wait_for(receive(), remaining)
                except asyncio.TimeoutError:
                    return await reject(408, 'Request body timeout')
                if msg['type'] == 'http.disconnect':
                    return
                chunk = msg.get('body', b'')
                if len(payload) + len(chunk) > max_body:
                    return await reject(413, 'Request body too large')
                payload.extend(chunk)
                if not msg.get('more_body', False):
                    break
            if lengths and len(payload) != int(lengths[0]):
                return await reject(400, 'Invalid content length')
            replayed = False
            async def replay():
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {'type':'http.request','body':bytes(payload),'more_body':False}
                return await receive()
            await self.app(scope, replay, wrapped_send)
        except Exception as exc:
            # No raw request data, credentials, SQL parameters or exception text in logs.
            logger.error('request_failed id=%s error_type=%s', rid, type(exc).__name__)
            if started:
                raise
            await reject(500, 'Internal server error')
        finally:
            if admitted:
                with self.lock:
                    self.active -= 1
            if ai_admitted:
                self.leave_ai()
            route = getattr(scope.get('route'), 'path', 'unmatched')
            logger.info('request id=%s method=%s route=%s status=%d elapsed_ms=%.1f', rid, method, route, status, (time.monotonic()-start)*1000)
