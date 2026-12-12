import argparse,json,math
from pathlib import Path
from job_ai_engine.core.engine import JobEngine

def metrics(ids,relevant,k):
    ids=ids[:k]; hits=[int(i in relevant) for i in ids]
    dcg=sum(h/math.log2(i+2) for i,h in enumerate(hits))
    ideal=sum(1/math.log2(i+2) for i in range(min(k,len(relevant))))
    return dict(precision=sum(hits)/k,recall=sum(hits)/len(relevant),mrr=next((1/(i+1) for i,h in enumerate(hits) if h),0),ndcg=dcg/ideal)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--k',type=int,default=5); p.add_argument('--threshold',type=float,default=.82); p.add_argument('--model'); args=p.parse_args()
    if args.k<1: p.error('k must be positive')
    from job_ai_engine.core.engine import E5Encoder,MODEL
    e = JobEngine(':memory:', E5Encoder(args.model or MODEL), args.threshold)
    root = Path(__file__).resolve().parents[1]
    e.seed(root/'data/jobs.json'); queries=json.loads((root/'data/eval.json').read_text(encoding='utf-8'))
    for mode in ('keyword','semantic','hybrid'):
        results=[]; abstain=[]
        for item in queries:
            ids=[j['id'] for j in e.search(item['query'],args.k,mode)]; rel=set(item['relevant_ids'])
            if rel: results.append(metrics(ids,rel,args.k))
            else: abstain.append(not ids)
            print(mode,item['query'],ids)
        print(mode, {m:round(sum(r[m] for r in results)/len(results),4) for m in results[0]},'no-match accuracy:',sum(abstain)/max(1,len(abstain)))
    e.close()
if __name__=='__main__': main()
