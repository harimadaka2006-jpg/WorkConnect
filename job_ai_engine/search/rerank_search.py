"""Optional second-stage relevance filter for the existing JobEngine.
Run: python rerank_search.py --evaluate
     python rerank_search.py --cutoff 0.01 --relative-cutoff 0.05 --debug
"""
import argparse
import json
import math
from pathlib import Path
import numpy as np
from job_ai_engine.core.engine import JobEngine, job_text
from job_ai_engine.evaluation.evaluate import metrics

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'BAAI/bge-reranker-v2-m3'
NEGATIVES = ['Java software developer', 'Data scientist', 'Doctor', 'Pilot',
             'Machine learning engineer', 'Bank manager']

class RelevanceModel:
    def __init__(self, batch_size=4):
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        self.torch = torch
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL)
        self.model = AutoModelForSequenceClassification.from_pretrained(MODEL)
        if self.device == 'cuda':
            self.model.half()
        self.model.to(self.device).eval()
        self.batch_size = batch_size

    def score(self, query, jobs):
        scores = []
        with self.torch.inference_mode():
            for start in range(0, len(jobs), self.batch_size):
                docs = [job_text(j) for j in jobs[start:start+self.batch_size]]
                inputs = self.tokenizer([query]*len(docs), docs, padding=True,
                                        truncation=True, max_length=256,
                                        return_tensors='pt').to(self.device)
                logits = self.model(**inputs).logits.reshape(-1).float()
                scores.extend(logits.sigmoid().cpu().tolist())
        return scores

class RerankedSearch:
    def __init__(self, engine, scorer, candidate_k=30):
        self.engine = engine
        self.scorer = scorer
        self.candidate_k = candidate_k

    def candidates(self, query, **filters):
        if not query.strip():
            return []
        jobs = self.engine.search(query.strip(), top_k=self.candidate_k,
                                  mode='hybrid', **filters)
        if not jobs:
            return []
        scores = self.scorer.score(query.strip(), jobs)
        if len(scores) != len(jobs):
            raise RuntimeError('Unexpected number of reranker scores')
        ranked = [{**j, 'reranker_score': float(s)} for j, s in zip(jobs, scores)
                  if math.isfinite(float(s))]
        return sorted(ranked, key=lambda j: (-j['reranker_score'], j['id']))

    @staticmethod
    def select(ranked, cutoff, k=5, relative_cutoff=0.0):
        if not ranked:
            return []
        peak = max(j['reranker_score'] for j in ranked)
        minimum = max(cutoff, peak * relative_cutoff)
        return [j for j in ranked if j['reranker_score'] >= minimum][:k]

    def search(self, query, cutoff=0.01, k=5, relative_cutoff=0.0, **filters):
        return self.select(self.candidates(query, **filters), cutoff, k, relative_cutoff)


def evaluate(searcher, k, cutoff):
    queries = json.loads((ROOT/'data/eval.json').read_text(encoding='utf-8'))
    queries.extend({'query': q, 'relevant_ids': []} for q in NEGATIVES
                   if q.casefold() not in {x['query'].casefold() for x in queries})
    cached = []
    for item in queries:
        ranked = searcher.candidates(item['query'])
        rel = set(item['relevant_ids'])
        cached.append((item['query'], rel, ranked))
        if not rel:
            peak = ranked[0]['reranker_score'] if ranked else None
            print('No-match query:', item['query'], 'peak:', None if peak is None else round(peak, 5), 'top job:', ranked[0]['title'] if ranked else None)
    positives = sum(bool(rel) for _,rel,_ in cached)
    negatives = len(cached)-positives
    print(f'\nDevelopment set: {positives} positive, {negatives} no-match queries')
    print(f'Absolute cutoff: {cutoff}')
    print('relative P@K     R@K     MRR     NDCG    no-match    positive-empty')
    for relative in (0.0, 0.01, 0.02, 0.05, 0.10, 0.20):
        rows, rejected, empty = [], 0, 0
        for _, rel, ranked in cached:
            ids = [j['id'] for j in searcher.select(ranked, cutoff, k, relative)]
            if rel:
                rows.append(metrics(ids, rel, k))
                empty += not ids
            else:
                rejected += not ids
        avg = [np.mean([r[m] for r in rows]) for m in ('precision','recall','mrr','ndcg')]
        print(f'{relative:5.2f}   ' + '  '.join(f'{m:.4f}' for m in avg)
              + f'   {rejected}/{negatives}        {empty}/{positives}')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--evaluate', action='store_true')
    p.add_argument('--cutoff', type=float, default=.01)
    p.add_argument('--relative-cutoff', type=float, default=0.0)
    p.add_argument('--candidate-threshold', type=float, default=.78)
    p.add_argument('--candidate-k', type=int, default=30)
    p.add_argument('--batch-size', type=int, default=4)
    p.add_argument('--k', type=int, default=5)
    p.add_argument('--debug', action='store_true')
    a = p.parse_args()
    if not all(0 <= x <= 1 for x in (a.cutoff, a.candidate_threshold, a.relative_cutoff)):
        p.error('Thresholds must be between 0 and 1')
    if a.k < 1 or a.candidate_k < a.k or a.batch_size < 1:
        p.error('Require candidate-k >= k >= 1 and batch-size >= 1')
    # Evaluation uses a fresh sample database; does not modify your live jobs.
    e = JobEngine(':memory:' if a.evaluate else str(ROOT/'jobs.db'),
                  min_similarity=a.candidate_threshold)
    try:
        if not e.jobs:
            e.seed(ROOT/'data/jobs.json')
        scorer = RelevanceModel(a.batch_size)
        searcher = RerankedSearch(e, scorer, a.candidate_k)
        print('Device:', scorer.device, '| Jobs:', len(e.jobs))
        if a.evaluate:
            evaluate(searcher, a.k, a.cutoff)
            return
        print('Experimental reranker cutoff:', a.cutoff, '| Relative:', a.relative_cutoff, '| Candidate threshold:', a.candidate_threshold)
        while True:
            q = input('\nSearch (exit to stop): ').strip()
            if q.casefold() == 'exit':
                break
            if not q:
                continue
            ranked = searcher.candidates(q)
            jobs = searcher.select(ranked, a.cutoff, a.k, a.relative_cutoff)
            if a.debug:
                for j in ranked[:10]:
                    print(f"  candidate {j['id']}: {j['title']} | BGE={j['reranker_score']:.5f} | E5={j['semantic_similarity']:.5f}")
            if not jobs:
                print('No relevant jobs found.')
                if ranked:
                    print('Highest rejected reranker score:', round(ranked[0]['reranker_score'], 5))
            for i,j in enumerate(jobs,1):
                print(f"{i}. {j['title']} | {j['wage']}/{j['wage_type']} | "
                      f"reranker={j['reranker_score']:.5f} | E5={j['semantic_similarity']:.5f}")
    finally:
        e.close()

if __name__ == '__main__':
    main()
