"""No database writes. Run once against a freshly started local backend."""
import httpx
from app.core.config import settings


def main():
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=15) as c:
        def check(label, condition):
            if not condition: raise AssertionError(label)
            print('PASS:',label,flush=True)
        r=c.get('/api/v1/health'); check('Backend health',r.status_code==200)
        check('Security headers and request ID',r.headers.get('x-content-type-options')=='nosniff' and r.headers.get('x-frame-options')=='DENY' and bool(r.headers.get('x-request-id')))
        check('Database health',c.get('/api/v1/health/database').status_code==200)
        check('Unauthorized private API',c.get('/api/v1/users/me').status_code==401)
        check('Unauthorized admin API',c.get('/api/v1/admin/jobs').status_code==401)
        check('Invalid Host rejected',c.get('/',headers={'Host':'invalid.example'}).status_code==400)
        check('Oversized JSON rejected',c.post('/api/v1/auth/register',content=b'x'*(settings.HTTP_MAX_BODY_BYTES+1)).status_code==413)
        check('Oversized audio rejected',c.post('/api/v1/ai/voice-search',content=b'x'*(10*1024*1024+1)).status_code==413)
        if settings.CORS_ORIGINS:
            preflight={'Origin':settings.CORS_ORIGINS[0],'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'Authorization'}
            check('Allowed CORS',c.options('/api/v1/ai/search',headers=preflight).status_code==200)
            check('Disallowed CORS',c.options('/api/v1/ai/search',headers=preflight|{'Origin':'https://invalid.example'}).status_code==400)
        if settings.HARDEN_RATE_ENABLED and settings.RATE_LOGIN<=30 and settings.RATE_GENERAL>=settings.RATE_LOGIN+15:
            # Invalid JSON schema, not real account login attempts.
            for _ in range(settings.RATE_LOGIN):
                check('Invalid login payload rejected',c.post('/api/v1/auth/login',json={}).status_code==422)
            r=c.post('/api/v1/auth/login',json={},headers={'X-Forwarded-For':'198.51.100.7'})
            check('Login rate limit cannot be bypassed by forwarded IP',r.status_code==429 and bool(r.headers.get('retry-after')))
        else:
            raise SystemExit('Live rate test requires default or compatible enabled limits')
        print('Live security checks completed. No user accounts created.')

if __name__=='__main__': main()
