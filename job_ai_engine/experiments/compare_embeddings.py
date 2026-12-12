"""Compare E5 models on grouped synthetic validation/test queries, no training."""
import argparse
import gc
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]

def evaluate(model_name, docs, queries):
    import numpy as np
    import torch
    from sentence_transformers import SentenceTransformer
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = SentenceTransformer(model_name, device=device)
    model.max_seq_length = 256
    if device == 'cuda':
        model.half()
    d = model.encode(['passage: '+j['text'] for j in docs], batch_size=8, normalize_embeddings=True, show_progress_bar=False).astype(np.float32)
    q = model.encode(['query: '+x['query'] for x in queries], batch_size=8, normalize_embeddings=True, show_progress_bar=False).astype(np.float32)
    scores = q @ d.T
    rows = []
    for query, s in zip(queries, scores):
        relevant = set(query['relevant_ids'])
        order = np.argsort(-s, kind='stable')
        hits = [docs[i]['id'] in relevant for i in order]
        rank = next((i+1 for i, hit in enumerate(hits) if hit), None)
        dcg = sum(hit/math.log2(i+2) for i,hit in enumerate(hits[:5]))
        idcg = sum(1/math.log2(i+2) for i in range(min(5,len(relevant))))
        rows.append([float(hits[0]),sum(hits[:3])/len(relevant),sum(hits[:5])/len(relevant),1/rank if rank else 0,dcg/idcg])
        print(f"{query['query']} -> {docs[order[0]]['role']} | first relevant rank: {rank}")
    print('Model:', model_name, '| Device:', device)
    print(dict(zip(['hit@1','recall@3','recall@5','mrr','ndcg@5'],np.mean(rows,axis=0).round(4).tolist())))
    del model
    gc.collect()
    if device == 'cuda': torch.cuda.empty_cache()

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--data',type=Path,default=ROOT/'training_data')
    p.add_argument('--split',choices=['validation','test'],default='validation')
    p.add_argument('--model',action='append',help='Repeat for multiple models; defaults to pretrained E5.')
    a=p.parse_args()
    docs = [j for split in ('train','validation','test') for j in read(a.data/f'{split}_jobs.jsonl')]
    queries=read(a.data/f'{a.split}_queries.jsonl')
    print(f'Synthetic {a.split}: {len(queries)} queries; {len(docs)} candidate documents. Exact-occupation labels.')
    for name in a.model or ['intfloat/multilingual-e5-small']:
        evaluate(name,docs,queries)

if __name__=='__main__': main()
