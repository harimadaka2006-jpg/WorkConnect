from contextlib import asynccontextmanager
from pathlib import Path
import os
from typing import Literal
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from job_ai_engine.core.engine import JobEngine, risk_flags

class Filters(BaseModel):
    wage_type: Literal['hourly','daily','monthly']|None=None
    min_wage: float|None=Field(default=None,ge=0)
    latitude: float|None=Field(default=None,ge=-90,le=90)
    longitude: float|None=Field(default=None,ge=-180,le=180)
    radius_km: float|None=Field(default=None,gt=0,le=10000)
    category: str|None=None
    @model_validator(mode='after')
    def check_filters(self):
        if (self.latitude is None)!=(self.longitude is None): raise ValueError('Provide both coordinates')
        if self.radius_km is not None and self.latitude is None: raise ValueError('Radius requires coordinates')
        if self.min_wage is not None and self.wage_type is None: raise ValueError('Minimum wage requires wage_type')
        return self
class Search(Filters):
    query: str=Field(min_length=1,max_length=500)
    top_k:int=Field(default=10,ge=1,le=100)
    mode:Literal['hybrid','keyword','semantic']='hybrid'
class Feed(Filters):
    user_id:str=Field(min_length=1,max_length=128)
    top_k:int=Field(default=10,ge=1,le=100)
class Job(BaseModel):
    id:int=Field(gt=0)
    title:str=Field(min_length=1,max_length=200)
    description:str=Field(min_length=1,max_length=3000)
    wage:float=Field(ge=0)
    wage_type:Literal['hourly','daily','monthly']
    category:str|None=None
    latitude:float|None=Field(default=None,ge=-90,le=90)
    longitude:float|None=Field(default=None,ge=-180,le=180)
    status:Literal['OPEN','CLOSED','FILLED','EXPIRED']='OPEN'
    post_type:Literal['JOB_OPENING','GENERAL']='JOB_OPENING'
    @model_validator(mode='after')
    def coords(self):
        if (self.latitude is None)!=(self.longitude is None): raise ValueError('Provide both coordinates')
        return self
class Event(BaseModel):
    user_id:str=Field(min_length=1,max_length=128)
    kind:Literal['search','view','click','save','apply']
    job_id:int|None=None
    query:str|None=Field(default=None,max_length=500)
class Text(BaseModel):
    text:str=Field(min_length=1,max_length=3000)

def create_app(engine=None):
    @asynccontextmanager
    async def lifespan(app):
        e=engine or JobEngine(os.getenv('JOB_DB','jobs.db'))
        if engine is None and not e.jobs and os.getenv('JOB_SEED','1')=='1': e.seed(Path(__file__).parent/'data/jobs.json')
        app.state.engine=e
        try: yield
        finally:
            if engine is None: e.close()
    app=FastAPI(title='Local Work AI Engine',lifespan=lifespan)
    @app.get('/health')
    def health(r:Request):
        e=r.app.state.engine
        return {'status':'ok','jobs':len(e.jobs),'device':getattr(e.encoder,'device','test')}
    @app.post('/search')
    def search(body:Search,r:Request): return r.app.state.engine.search(**body.model_dump())
    @app.post('/recommend')
    def recommend(body:Feed,r:Request): return r.app.state.engine.recommend(**body.model_dump())
    @app.put('/jobs')
    def job(body:Job,r:Request): return r.app.state.engine.upsert(body.model_dump())
    @app.post('/events',status_code=201)
    def event(body:Event,r:Request):
        try: r.app.state.engine.event(**body.model_dump())
        except ValueError as e: raise HTTPException(400,str(e)) from e
        return {'recorded':True}
    @app.delete('/events/{user_id}')
    def reset(user_id:str,r:Request):
        r.app.state.engine.reset(user_id); return {'reset':True}
    @app.post('/classify')
    def classify(body:Text,r:Request): return r.app.state.engine.classify(body.text)
    @app.post('/risk-check')
    def risk(body:Text): return {'flags':risk_flags(body.text),'note':'Heuristic signals for human review, not a fraud verdict'}
    return app
app=create_app()
