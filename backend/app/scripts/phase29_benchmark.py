"""Read-only local benchmark; no credentials or disposable writes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import time
import math
import httpx


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--requests',type=int,default=40)
    p.add_argument('--concurrency',type=int,default=4)
    a=p.parse_args()
    if not 1 <= a.requests <= 100 or not 1 <= a.concurrency <= 16:
        p.error('Allowed: 1-100 requests, 1-16 concurrency')
    def call(i):
        start=time.perf_counter()
        try:
            r=client.get('/api/v1/health/database' if i%2 else '/api/v1/jobs', params={} if i%2 else {'page_size':10})
            return r.status_code, (time.perf_counter()-start)*1000
        except httpx.HTTPError:
            return 'transport_error', (time.perf_counter()-start)*1000
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=15) as client:
        start=time.perf_counter()
        with ThreadPoolExecutor(max_workers=a.concurrency) as pool:
            results=list(pool.map(call,range(a.requests)))
        elapsed=time.perf_counter()-start
    times=sorted(t for _,t in results); codes=Counter(code for code,_ in results)
    print({'statuses':dict(codes),'p50_ms':round(times[math.ceil(.5*len(times))-1],2),'p95_ms':round(times[math.ceil(.95*len(times))-1],2),'requests_per_second':round(len(times)/elapsed,2)})
    if set(codes)!={200}:
        raise SystemExit('Benchmark did not return all HTTP 200 responses')

if __name__=='__main__': main()
