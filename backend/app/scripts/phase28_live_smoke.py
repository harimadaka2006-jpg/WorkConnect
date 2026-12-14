"""Run only on the local development database and backend, with AI services up."""
import argparse
import math
import time
from pathlib import Path
from uuid import uuid4
import httpx
from sqlalchemy import delete
from app.database.connection import SessionLocal
from app.core.security import create_access_token
from app.models.user import User
from app.models.job import Job
from app.models.application import Application
from app.models.indexing_task import IndexingTask
from app.repositories import UserRepository
from app.repositories.job_embedding_repository import JobEmbeddingRepository
from app.schemas import JobCreateRequest, JobModerationRequest, JobPublishRequest
from app.services import JobService
from app.services.indexing_service import IndexingService
from app.ai.client import AIClient


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dev-db-confirm',action='store_true',required=True)
    parser.add_argument('--telugu',type=Path)
    parser.add_argument('--hindi',type=Path)
    parser.add_argument('--english',type=Path)
    args=parser.parse_args()
    for filename in (args.telugu,args.hindi,args.english):
        if filename is not None and not filename.is_file(): parser.error(f'Audio file not found: {filename}')
    users=[]; jobs=[]; checks=0
    city=f'Phase28Smoke-{uuid4().hex[:12]}'
    def check(label, condition):
        nonlocal checks
        if not condition: raise AssertionError(label)
        checks+=1; print(f'PASS: {label}',flush=True)
    try:
        health=AIClient().health()
        check('Internal inference API healthy',health.dimension==384)
        print('E5 device:',health.device,'BGE device:',health.reranker_device,flush=True)
        with SessionLocal() as db:
            repo=UserRepository(db)
            def user(admin=False):
                u=repo.create(full_name='Phase28 disposable test user',email=f'{uuid4().hex}@example.com',password_hash='test-only')
                u.is_admin=admin; users.append(u.id); return u.id
            employer,worker,admin=user(),user(),user(True);db.commit()
            service=JobService(db)
            def job(title,description,category,publish=True):
                j=service.create_job(employer,JobCreateRequest(title=title,description=description,category=category,wage_amount='700',wage_type='daily',location=city,city=city,workers_required=2))
                jobs.append(j.id)
                if publish:
                    service.moderate_job(admin,j.id,JobModerationRequest(moderation_status='approved',expected_content_hash=j.content_hash))
                    j=service.publish_job(employer,j.id,JobPublishRequest())
                return j.id
            farm=job('Paddy harvesting workers','Harvest ripe rice crops in paddy fields. Agricultural farm workers needed.','Agriculture')
            vegetable=job('Vegetable harvesting workers','Pick vegetables on a farm during seasonal crop harvesting.','Agriculture')
            construction=job('Bricklaying construction workers','Build brick walls and mix cement on construction sites.','Construction')
            risky=job('Suspicious test vacancy','Share your bank OTP to confirm employment.','Agriculture',False)
        indexing=IndexingService(job_ids=[farm,vegetable,construction])
        for _ in range(10):
            if not indexing.process_one(): break
        # If a separate worker is already running, let its claims finish.
        deadline=time.monotonic()+180
        while True:
            with SessionLocal() as db:
                ready=all(JobEmbeddingRepository(db).get(jid) is not None for jid in (farm,vegetable,construction))
            if ready or time.monotonic()>=deadline: break
            time.sleep(2)
        check('Real E5 vectors persisted in MySQL',ready)
        with httpx.Client(base_url='http://127.0.0.1:8000/api/v1',timeout=180.,trust_env=False) as http:
            def request(method,path,uid=worker,**kwargs):
                start=time.perf_counter()
                r=http.request(method,path,headers={'Authorization':'Bearer '+create_access_token(uid)},**kwargs)
                r.raise_for_status(); print(f'{method} {path}: {time.perf_counter()-start:.2f}s',flush=True)
                return r.json()
            def ids(data):return {i['job']['id'] for i in data['items']}
            search=request('POST','/ai/search',json={'query':'paddy harvesting','city':city,'top_k':5})
            check('Text retrieval returns a relevant real MySQL job',farm in ids(search))
            check('All search IDs belong to the isolated test catalog',ids(search)<={farm,vegetable,construction})
            none=request('POST','/ai/search',json={'query':'aircraft pilot','city':city})
            check('Occupation filter rejects mismatched pilot query',none['count']==0)
            # Small labelled diagnostic against the actual integrated catalog.
            # No threshold tuning or claims about independent model accuracy.
            cases=[('paddy harvesting',{farm}),('vegetable harvesting',{vegetable}),
                   ('bricklaying',{construction}),('వరి కోత',{farm}),
                   ('खेती का काम',{farm,vegetable}),('vari kota',{farm})]
            metrics=[]
            k=3
            for query,relevant in cases:
                data=request('POST','/ai/search',json={'query':query,'city':city,'top_k':k})
                ranked=[i['job']['id'] for i in data['items']]
                hits=[int(jid in relevant) for jid in ranked]
                dcg=sum(h/math.log2(i+2) for i,h in enumerate(hits))
                ideal=sum(1/math.log2(i+2) for i in range(min(k,len(relevant))))
                metrics.append((sum(hits)/k,sum(hits)/len(relevant),next((1/(i+1) for i,h in enumerate(hits) if h),0),dcg/ideal))
                print('Diagnostic:',query,'| returned:',ranked,'| relevant:',sorted(relevant),flush=True)
            means=[sum(row[i] for row in metrics)/len(metrics) for i in range(4)]
            print('Integrated synthetic diagnostic:',dict(zip(('P@3','R@3','MRR','NDCG@3'),[round(x,4) for x in means])),flush=True)
            classification=request('POST','/ai/classify',json={'title':'Paddy harvesting workers'})
            check('Real classification rules',classification['category']=='Agriculture')
            screened=request('POST',f'/admin/jobs/{risky}/screen',uid=admin)
            check('Real risk screening persisted and flagged draft',screened['job']['moderation_status']=='flagged' and screened['screening']['rule_score']>=5)
            request('PUT',f'/saved-jobs/{vegetable}')
            request('POST',f'/jobs/{farm}/applications',json={})
            feed=request('POST','/ai/recommendations',json={'city':city})
            check('Recommendation excludes real applied job',farm not in ids(feed) and vegetable in ids(feed))
            for lang,path in [('te',args.telugu),('hi',args.hindi),('en',args.english)]:
                if path is None:
                    print(f'SKIP: {lang} live voice (no recording supplied)',flush=True);continue
                result=request('POST','/ai/voice-search',params={'language':lang,'city':city,'top_k':5},content=path.read_bytes())
                check(f'{lang} real speech produces a transcript',bool(result['transcript'].strip()) and result['language']==lang)
                print('Transcript:',result['transcript'],'| matching jobs:',ids(result),'| verify spoken meaning manually',flush=True)
                if lang in ('te','hi'):
                    check(f'{lang} agriculture voice retrieval for existing sample',bool(ids(result)&{farm,vegetable}))
        final_health=AIClient().health()
        print('PyTorch GPU memory MiB (model process only):', {k:v for k,v in final_health.model_dump().items() if k.startswith('cuda_')},flush=True)
        print(f'{checks} live checks passed. These are functional smoke checks, not measured AI accuracy.',flush=True)
        return 0
    finally:
        # Never delete or modify unrelated real records.
        with SessionLocal() as db:
            if jobs:
                db.execute(delete(Application).where(Application.job_id.in_(jobs)))
                db.execute(delete(IndexingTask).where(IndexingTask.job_id.in_(jobs)))
                db.execute(delete(Job).where(Job.id.in_(jobs)))
            if users: db.execute(delete(User).where(User.id.in_(users)))
            db.commit()
        print('Disposable test records cleaned up.',flush=True)


if __name__=='__main__':
    raise SystemExit(main())
