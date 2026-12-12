"""Small-catalog hybrid search and personalized recommendations."""
import math, os, re, sqlite3, json, time, threading, unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from functools import lru_cache
import numpy as np

MODEL = os.getenv('JOB_MODEL', 'intfloat/multilingual-e5-small')
CATEGORIES = {
 'Agriculture':'farming harvesting crops paddy planting irrigation agricultural farm field వ్యవసాయం పంట పొలం खेती कृषि',
 'Construction':'construction bricklaying masonry cement concrete building scaffolding నిర్మాణం मकान निर्माण',
 'Domestic':'housekeeping house cleaning laundry utensils domestic maid ఇంటి పని శుభ్రం सफाई',
 'Electrical':'electrician wiring electrical switches electrical repair విద్యుత్ बिजली',
 'Plumbing':'plumber pipes taps leakage plumbing పైపు पानी नल',
 'Driving':'driver driving tractor truck delivery vehicle డ్రైవర్ चालक',
 'Painting':'painting painter walls paint రంగు पेंट',
 'Cooking':'cook chef kitchen meals food preparation వంట खाना रसोई',
 'Gardening':'garden gardening pruning lawn plants gardener తోట बागवानी',
 'Security':'security guard watchman guarding కాపలా सुरक्षा',
 'Warehouse':'warehouse packing loading inventory logistics గిడ్డంగి गोदाम',
 'Other':'other work miscellaneous services'
}
STOP=set('i am a an the is are for to of in on me my want need looking jobs job work near please can you required wanted'.split())

def tokens(text):
    # Keep combining marks (essential for Indic scripts).
    text=unicodedata.normalize('NFKC',text).casefold()
    text=''.join(c if unicodedata.category(c)[0] in 'LNM' else ' ' for c in text)
    return [x for x in text.split() if x not in STOP]

class BM25:
    def __init__(self, documents, k1=1.5,b=.75):
        self.k1=k1; self.b=b; self.n=len(documents)
        self.lengths=np.array([len(d) for d in documents],dtype=np.float32)
        self.avg=float(self.lengths.mean()) if self.n else 1.
        self.postings=defaultdict(list)
        for i,d in enumerate(documents):
            for word,tf in Counter(d).items(): self.postings[word].append((i,tf))
    def score(self, query):
        scores=np.zeros(self.n,dtype=np.float32)
        for word in set(tokens(query)):
            posting=self.postings.get(word,[])
            if not posting: continue
            ids,tf=map(np.asarray,zip(*posting)); ids=ids.astype(int)
            idf=math.log1p((self.n-len(ids)+.5)/(len(ids)+.5))
            scores[ids]+=idf*tf*(self.k1+1)/(tf+self.k1*(1-self.b+self.b*self.lengths[ids]/max(self.avg,1e-8)))
        return scores

class E5Encoder:
    def __init__(self, name=MODEL):
        import torch
        from sentence_transformers import SentenceTransformer
        self.device='cuda' if torch.cuda.is_available() else 'cpu'
        self.model=SentenceTransformer(name,device=self.device)
        self.model.max_seq_length=256
        if self.device=='cuda': self.model.half()
        self.batch=int(os.getenv('JOB_BATCH_SIZE','16'))
    def encode(self, texts, query=False):
        prefix='query: ' if query else 'passage: '
        if not texts: return np.empty((0,384),np.float32)
        x=self.model.encode([prefix+t for t in texts],batch_size=self.batch,normalize_embeddings=True,convert_to_numpy=True,show_progress_bar=False).astype(np.float32)
        return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-8)
    @lru_cache(maxsize=512)
    def query(self,text): return self.encode([text],True)[0]

def distance_km(a,b,c,d):
    p,q=map(math.radians,(a,c)); dp=q-p; dl=math.radians(d-b)
    x=math.sin(dp/2)**2+math.cos(p)*math.cos(q)*math.sin(dl/2)**2
    return 6371*2*math.asin(math.sqrt(min(1,max(0,x))))

def risk_flags(text):
    text=unicodedata.normalize('NFKC',text).casefold()
    rules={'upfront_fee':r'\b(?:registration|joining|processing|security) fee\b|\bpay (?:a |the )?deposit\b', 'credential_request':r'\b(?:share|send|provide) (?:your )?(?:otp|pin|password)\b', 'guaranteed_income':r'\bguaranteed income\b|\bearn without working\b'}
    return [k for k,v in rules.items() if re.search(v,text)]

def job_text(j): return j['title']+'. '+j['description']

def rrf(rankings,k=60):
    score=defaultdict(float)
    for ranking in rankings:
        for rank,idx in enumerate(ranking,1): score[int(idx)]+=1/(k+rank)
    return score

class JobEngine:
    def __init__(self, db_path='jobs.db',encoder=None,min_similarity=None):
        self.lock=threading.RLock(); self.encoder=encoder if encoder is not None else E5Encoder()
        self.min_similarity=float(os.getenv('JOB_MIN_SIMILARITY','0.82')) if min_similarity is None else min_similarity
        self.db=sqlite3.connect(db_path,check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, job_id INTEGER, query TEXT, ts REAL NOT NULL)')
        self.db.execute('CREATE INDEX IF NOT EXISTS events_user ON events(user_id, ts DESC)')
        self.db.commit(); self.refresh()
    def close(self): self.db.close()
    def refresh(self):
        previous={j['id']:(job_text(j),v) for j,v in zip(getattr(self,'jobs',[]),getattr(self,'vectors',[]))}
        self.jobs=[json.loads(r[0]) for r in self.db.execute('SELECT payload FROM jobs ORDER BY id')]
        self.ids={j['id']:i for i,j in enumerate(self.jobs)}
        self.bm25=BM25([tokens(job_text(j)+' '+j.get('category','')) for j in self.jobs])
        changed=[j for j in self.jobs if j['id'] not in previous or previous[j['id']][0]!=job_text(j)]
        new={j['id']:v for j,v in zip(changed,self.encoder.encode([job_text(j) for j in changed]))} if changed else {}
        self.vectors=np.stack([new[j['id']] if j['id'] in new else previous[j['id']][1] for j in self.jobs]) if self.jobs else self.encoder.encode([])
    def seed(self, path):
        with self.lock, self.db:
            for j in json.loads(Path(path).read_text(encoding='utf-8')):
                j.setdefault('created_at',time.time()); j.setdefault('status','OPEN'); j.setdefault('post_type','JOB_OPENING')
                self.db.execute('INSERT OR IGNORE INTO jobs VALUES(?,?)',(j['id'],json.dumps(j,ensure_ascii=False)))
            self.refresh()
    def classify(self,text):
        with self.lock:
            names=list(CATEGORIES)
            # Reuse semantic model for zero-shot category suggestion.
            if not hasattr(self,'category_vectors'): self.category_vectors=self.encoder.encode([n+' '+CATEGORIES[n] for n in names])
            scores=self.category_vectors @ self.encoder.query(text)
            i=int(np.argmax(scores)); return {'category':names[i],'similarity':float(scores[i])}
    def upsert(self,j):
        with self.lock, self.db:
            j=dict(j); previous=self.jobs[self.ids[j['id']]] if j['id'] in self.ids else {}
            j.setdefault('created_at',previous.get('created_at',time.time())); j.setdefault('status','OPEN'); j.setdefault('post_type','JOB_OPENING')
            if not j.get('category'): j['category']=self.classify(job_text(j))['category']
            self.db.execute('INSERT OR REPLACE INTO jobs VALUES(?,?)',(j['id'],json.dumps(j,ensure_ascii=False)))
            self.refresh(); return j
    def eligible(self, wage_type=None,min_wage=None,latitude=None,longitude=None,radius_km=None,category=None):
        if (latitude is None)!=(longitude is None): raise ValueError('Provide both latitude and longitude')
        if radius_km is not None and latitude is None: raise ValueError('Radius requires coordinates')
        if min_wage is not None and not wage_type: raise ValueError('Minimum wage requires wage_type; different pay periods cannot be directly compared')
        idx=[]; distances={}
        for i,j in enumerate(self.jobs):
            if j.get('status')!='OPEN' or j.get('post_type')!='JOB_OPENING': continue
            if wage_type and j.get('wage_type')!=wage_type: continue
            if min_wage is not None and j.get('wage',0)<min_wage: continue
            if category and j.get('category','').casefold()!=category.casefold(): continue
            d=None
            if latitude is not None and j.get('latitude') is not None and j.get('longitude') is not None:
                d=distance_km(latitude,longitude,j['latitude'],j['longitude'])
            if radius_km is not None and (d is None or d>radius_km): continue
            distances[i]=d; idx.append(i)
        return np.array(idx,dtype=int),distances
    def result(self,i,score,distance,semantic=None,keyword=None):
        return {**self.jobs[i],'ranking_score':round(float(score),6),'semantic_similarity':None if semantic is None else round(float(semantic),6),'bm25_score':None if keyword is None else round(float(keyword),6),'distance_km':None if distance is None else round(distance,2),'risk_flags':risk_flags(job_text(self.jobs[i]))}
    def search(self,query,top_k=10,mode='hybrid',**filters):
        if not query.strip(): return []
        if mode not in ('hybrid','semantic','keyword'): raise ValueError('Invalid search mode')
        with self.lock:
            ids,dist=self.eligible(**filters)
            if not len(ids): return []
            lexical=self.bm25.score(query) if mode!='semantic' else np.zeros(len(self.jobs))
            semantic=self.vectors @ self.encoder.query(query.strip()) if mode!='keyword' else np.zeros(len(self.jobs))
            kw=ids[lexical[ids]>0]; sm=ids[semantic[ids]>=self.min_similarity] if mode!='keyword' else np.array([],dtype=int)
            depth=max(100,top_k*5)
            kw=kw[np.argsort(-lexical[kw],kind='stable')][:depth]; sm=sm[np.argsort(-semantic[sm],kind='stable')][:depth]
            if mode=='keyword': base={int(i):float(lexical[i]) for i in kw}
            elif mode=='semantic': base={int(i):float(semantic[i]) for i in sm}
            else: base=rrf([kw,sm])
            if not base: return []
            peak=max(base.values()); now=time.time(); ranked=[]
            for i,s in base.items():
                fresh=math.exp(-max(0,now-self.jobs[i]['created_at'])/(14*86400))
                proximity=1/(1+dist[i]/10) if dist[i] is not None else 0
                # Keep relevance dominant; distance and freshness only modest boosts.
                final=.90*s/max(peak,1e-8)+.07*proximity+.03*fresh
                ranked.append((final,i))
            ranked.sort(key=lambda x:(-x[0],self.jobs[x[1]]['id']))
            return [self.result(i,s,dist[i],semantic[i] if mode!='keyword' else None,lexical[i] if mode!='semantic' else None) for s,i in ranked[:top_k]]
    def event(self,user_id,kind,job_id=None,query=None):
        if kind not in ('search','view','click','save','apply'): raise ValueError('Invalid event')
        with self.lock,self.db:
            if kind=='search' and not (query and query.strip()): raise ValueError('Search requires query')
            if kind!='search' and job_id not in self.ids: raise ValueError('Unknown job id')
            self.db.execute('INSERT INTO events(user_id,kind,job_id,query,ts) VALUES(?,?,?,?,?)',(user_id,kind,job_id,query,time.time()))
    def reset(self,user_id):
        with self.lock,self.db: self.db.execute('DELETE FROM events WHERE user_id=?',(user_id,))
    def recommend(self,user_id,top_k=10,**filters):
        with self.lock:
            ids,dist=self.eligible(**filters)
            if not len(ids): return []
            events=self.db.execute('SELECT kind,job_id,query,ts FROM events WHERE user_id=? ORDER BY ts DESC LIMIT 100',(user_id,)).fetchall()
            weights={'search':1.,'view':.5,'click':1.5,'save':3.,'apply':5.}; seen=set(); applied=set(); vectors=[]; w=[]; now=time.time()
            for kind,jid,q,ts in events:
                key=(kind,jid,q)
                if key in seen: continue
                seen.add(key)
                if kind=='apply': applied.add(jid)
                if kind=='search' and q: v=self.encoder.query(q.strip())
                elif jid in self.ids: v=self.vectors[self.ids[jid]]
                else: continue
                vectors.append(v); w.append(weights[kind]*math.exp(-max(0,now-ts)/(30*86400)))
            profile=None
            if vectors and sum(w)>1e-8:
                profile=np.average(np.array(vectors),axis=0,weights=w); norm=np.linalg.norm(profile)
                profile=profile/norm if norm>1e-8 else None
            sims=self.vectors@profile if profile is not None else None
            ranked=[]
            for i in ids:
                j=self.jobs[i]
                if j['id'] in applied: continue
                fresh=math.exp(-max(0,now-j['created_at'])/(14*86400)); prox=1/(1+dist[i]/10) if dist[i] is not None else 0
                if sims is None: score=.65*fresh+.35*prox
                else: score=.85*float(sims[i])+.10*prox+.05*fresh
                ranked.append((score,int(i)))
            ranked.sort(key=lambda x:(-x[0],self.jobs[x[1]]['id']))
            return [self.result(i,s,dist[i],None if sims is None else sims[i]) for s,i in ranked[:top_k]]
