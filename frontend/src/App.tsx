import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { BriefcaseBusiness, Search, Sparkles, MapPin, LogOut, UserRound } from 'lucide-react'
import { api, errorText, setSession, refreshToken } from './api/client'
import type { AuthResponse, UserResponse, JobListResponse, JobPublicResponse, AIResults, AIFilters, RankedJob } from './types/contracts'

type Mode = 'browse' | 'search' | 'recommend'
function JobCard({job, rank}: {job: JobPublicResponse; rank?: RankedJob}) {
 return <article className="job"><div className="eyebrow">{job.category || 'Job opportunity'}</div><h2>{job.title}</h2><p className="location"><MapPin size={16}/>{job.location}</p><p>{job.description}</p><strong>{new Intl.NumberFormat('en-IN',{style:'currency',currency:job.currency}).format(Number(job.wage_amount))} / {job.wage_type}</strong><p>{job.workers_required} worker(s) required · {job.experience_required} years experience</p>{rank?.distance_km != null && <p>{rank.distance_km.toFixed(1)} km away</p>}</article>
}
export default function App() {
 const qc=useQueryClient()
 const [user,setUser]=useState<UserResponse|null>(null)
 const [register,setRegister]=useState(false)
 const [authBusy,setAuthBusy]=useState(false)
 const [authError,setAuthError]=useState('')
 const [mode,setMode]=useState<Mode>('browse')
 const [query,setQuery]=useState('')
 const [city,setCity]=useState('')
 const [wage,setWage]=useState<AIFilters['wage_type']>(null)
 const [minWage,setMinWage]=useState('')
 const [submitted,setSubmitted]=useState({query:'',city:'',wage:null as AIFilters['wage_type'],minWage:''})
 const [page,setPage]=useState(1)
 const [run,setRun]=useState(0)
 useEffect(()=>{const expired=()=>{setUser(null);setMode('browse');qc.clear();setAuthError('Session expired. Sign in again.')};window.addEventListener('session-expired',expired);return()=>window.removeEventListener('session-expired',expired)},[qc])
 async function login(e:FormEvent<HTMLFormElement>){e.preventDefault();const f=new FormData(e.currentTarget);setAuthBusy(true);setAuthError('');try{const body={email:String(f.get('email')),password:String(f.get('password')), ...(register?{full_name:String(f.get('name'))}:{})};const {data}=await api.post<AuthResponse>(register?'/auth/register':'/auth/login',body);setSession(data);qc.clear();setUser(data.user)}catch(e){setAuthError(errorText(e))}finally{setAuthBusy(false)}}
 async function logout(){setAuthBusy(true);setAuthError('');try{const token=refreshToken();if(token)await api.post('/auth/logout',{refresh_token:token})}catch{setAuthError('Server logout failed; local session cleared.')}finally{setSession(null);setUser(null);setMode('browse');qc.clear();setAuthBusy(false)}}
 const filters:AIFilters={top_k:20,city:submitted.city||undefined,wage_type:submitted.wage||undefined,min_wage:submitted.minWage?Number(submitted.minWage):undefined}
 const browse=useQuery({queryKey:['jobs',submitted,page],queryFn:async({signal})=>(await api.get<JobListResponse>('/jobs',{signal,params:{search:submitted.query||undefined,city:filters.city,wage_type:filters.wage_type,min_wage:filters.min_wage,page,page_size:12}})).data,enabled:mode==='browse',retry:false})
 const ai=useQuery({queryKey:['ai',user?.id,mode,submitted,run],queryFn:async({signal})=>(await api.post<AIResults>(mode==='search'?'/ai/search':'/ai/recommendations',mode==='search'?{...filters,query:submitted.query}:filters,{signal})).data,enabled:!!user&&mode!=='browse'&&run>0&&(mode!=='search'||!!submitted.query),retry:false,staleTime:Infinity,refetchOnWindowFocus:false})
 const active=mode==='browse'?browse:ai
 function submit(e:FormEvent){e.preventDefault();setSubmitted({query:query.trim(),city:city.trim(),wage,minWage});setPage(1);setRun(v=>v+1)}
 function changeMode(m:Mode){setMode(m);setRun(0);setPage(1)}
 return <><header><div className="brand"><BriefcaseBusiness/> WorkConnect</div><div className="account">{user?<><UserRound size={18}/>{user.full_name}<button onClick={logout} disabled={authBusy}><LogOut size={16}/> Sign out</button></>: 'Employment marketplace'}</div></header><main><section className="hero"><div className="eyebrow">WORK • OPPORTUNITY • COMMUNITY</div><h1>Find work that fits your life.</h1><p>Explore local jobs or use intelligent search to find relevant opportunities.</p></section>
 {!user&&<section className="panel"><h2>{register?'Create an account':'Sign in for AI search'}</h2><form className="auth" onSubmit={login}>{register&&<label>Full name<input name="name" required minLength={2} maxLength={100}/></label>}<label>Email<input name="email" type="email" required maxLength={255}/></label><label>Password<input name="password" type="password" required autoComplete={register?'new-password':'current-password'}/></label><button className="primary" disabled={authBusy}>{authBusy?'Please wait…':register?'Register':'Sign in'}</button><button type="button" onClick={()=>{setRegister(!register);setAuthError('')}}>{register?'Already registered?':'Create account'}</button></form></section>}
 {authError&&<p role="alert" className="error">{authError}</p>}
 <section className="panel"><nav>{([['browse','Browse jobs'],['search','AI search'],['recommend','Recommended']] as const).map(([m,label])=><button key={m} disabled={m!=='browse'&&!user} className={mode===m?'selected':''} onClick={()=>changeMode(m)}>{m==='browse'?<Search size={16}/>:<Sparkles size={16}/>} {label}</button>)}</nav><form className="filters" onSubmit={submit}>{mode!=='recommend'&&<label>Job search<input value={query} onChange={e=>setQuery(e.target.value)} required={mode==='search'} maxLength={mode==='browse'?255:500} placeholder="e.g. paddy harvesting"/></label>}<label>City<input value={city} onChange={e=>setCity(e.target.value)} maxLength={100}/></label><label>Wage type<select value={wage||''} onChange={e=>setWage((e.target.value||null) as AIFilters['wage_type'])}><option value="">Any</option><option value="hourly">Hourly</option><option value="daily">Daily</option><option value="monthly">Monthly</option></select></label><label>Minimum wage<input type="number" min="0" max="9999999999.99" step="0.01" value={minWage} onChange={e=>setMinWage(e.target.value)}/></label><button className="primary">{mode==='recommend'?'Get recommendations':'Search'}</button></form></section>
 <section aria-live="polite"><h2>{mode==='browse'?'Available jobs':mode==='search'?'AI search results':'Recommended for you'}</h2>{active.isFetching&&<p>Loading jobs…</p>}{active.error&&<p className="error" role="alert">{errorText(active.error)}</p>}{mode==='browse'&&browse.data&&<><p>{browse.data.total} jobs found</p><div className="jobs">{browse.data.items.map(j=><JobCard key={j.id} job={j}/>)}</div>{!browse.data.items.length&&<p>No jobs found.</p>}<div className="pagination"><button disabled={page<=1} onClick={()=>setPage(p=>p-1)}>Previous</button> Page {page} <button disabled={page*12>=browse.data.total} onClick={()=>setPage(p=>p+1)}>Next</button></div></>}{mode!=='browse'&&run===0&&<p>Submit the form to load AI results.</p>}{mode!=='browse'&&run>0&&ai.data&&<><p>{ai.data.count} results {ai.data.normalized_query&&` · ${ai.data.normalized_query}`}</p>{ai.data.unindexed_candidates>0&&<p>Some jobs are not yet indexed for AI search.</p>}<div className="jobs">{ai.data.items.map(r=><JobCard key={r.job.id} job={r.job} rank={r}/>)}</div>{!ai.data.items.length&&<p>No relevant jobs found.</p>}</>}</section></main></>
}
