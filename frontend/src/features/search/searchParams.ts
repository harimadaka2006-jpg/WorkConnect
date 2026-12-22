import type { JobListParams, JobSort, WageType } from '../../services/api/endpoints'
import type { AISearchRequest } from '../../types/contracts'
import { displayState } from '../../lib/indianStates'

export type SearchMode = 'ai' | 'browse'

export interface SearchState {
  mode: SearchMode
  q: string
  city: string
  state: string
  category: string
  wageType: WageType | ''
  minWage: string
  sort: JobSort
  page: number
  /** "Near me" (smart search only): rounded device coordinates and a radius. */
  lat: string
  lon: string
  radius: string
}

export const RADIUS_OPTIONS = ['5', '10', '25', '50', '100'] as const
const DEFAULT_RADIUS = '25'

function coordinate(value: string | null, limit: number): string {
  const n = Number(value)
  return value !== null && value !== '' && Number.isFinite(n) && Math.abs(n) <= limit ? value : ''
}

const WAGE_TYPES: WageType[] = ['hourly', 'daily', 'monthly']
const SORTS: JobSort[] = ['newest', 'oldest', 'wage_high', 'wage_low']
export const BROWSE_PAGE_SIZE = 12
export const AI_TOP_K = 20

/** The URL is the single source of truth, so results survive reloads and can be shared. */
export function readSearchState(params: URLSearchParams, signedIn: boolean): SearchState {
  const wage = params.get('wage_type') as WageType | null
  const sort = params.get('sort') as JobSort | null
  const page = Number(params.get('page'))
  const requested = params.get('mode') === 'browse' ? 'browse' : params.get('mode') === 'ai' ? 'ai' : signedIn ? 'ai' : 'browse'
  return {
    mode: requested === 'ai' && signedIn ? 'ai' : 'browse',
    q: params.get('q') ?? '',
    city: params.get('city') ?? '',
    state: displayState(params.get('state')),
    category: params.get('category') ?? '',
    wageType: wage && WAGE_TYPES.includes(wage) ? wage : '',
    minWage: params.get('min_wage') ?? '',
    sort: sort && SORTS.includes(sort) ? sort : 'newest',
    page: Number.isInteger(page) && page > 0 ? page : 1,
    lat: coordinate(params.get('lat'), 90),
    lon: coordinate(params.get('lon'), 180),
    radius: (RADIUS_OPTIONS as readonly string[]).includes(params.get('radius') ?? '') ? params.get('radius')! : DEFAULT_RADIUS,
  }
}

export function hasNearMe(state: SearchState): boolean {
  return state.lat !== '' && state.lon !== ''
}

export function writeSearchState(state: SearchState): URLSearchParams {
  const out = new URLSearchParams()
  out.set('mode', state.mode)
  const entries: Array<[string, string]> = [
    ['q', state.q.trim()],
    ['city', state.city.trim()],
    ['state', state.state.trim()],
    ['category', state.category],
    ['wage_type', state.wageType],
    ['min_wage', state.wageType ? state.minWage : ''],
  ]
  for (const [key, value] of entries) if (value) out.set(key, value)
  if (state.mode === 'ai' && hasNearMe(state)) {
    out.set('lat', state.lat)
    out.set('lon', state.lon)
    out.set('radius', state.radius)
  }
  if (state.mode === 'browse') {
    if (state.sort !== 'newest') out.set('sort', state.sort)
    if (state.page > 1) out.set('page', String(state.page))
  }
  return out
}

function minWageNumber(state: SearchState): number | undefined {
  if (!state.wageType || state.minWage === '') return undefined
  const value = Number(state.minWage)
  return Number.isFinite(value) && value >= 0 ? value : undefined
}

/** Wage filters and wage sorting are only sent with a pay period (backend rule). */
export function toBrowseParams(state: SearchState): JobListParams {
  const wageSort = state.sort === 'wage_high' || state.sort === 'wage_low'
  return {
    search: state.q.trim() || undefined,
    city: state.city.trim() || undefined,
    state: state.state.trim() || undefined,
    category: state.category || undefined,
    wage_type: state.wageType || undefined,
    min_wage: minWageNumber(state),
    sort_by: wageSort && !state.wageType ? 'newest' : state.sort,
    page: state.page,
    page_size: BROWSE_PAGE_SIZE,
  }
}

export function toAiRequest(state: SearchState): AISearchRequest | null {
  const query = state.q.trim()
  if (!query) return null
  return {
    query: query.slice(0, 500),
    top_k: AI_TOP_K,
    city: state.city.trim() || null,
    state: state.state.trim() || null,
    category: state.category || null,
    wage_type: state.wageType || null,
    min_wage: minWageNumber(state) ?? null,
    ...(hasNearMe(state)
      ? { latitude: Number(state.lat), longitude: Number(state.lon), radius_km: Number(state.radius) }
      : {}),
  }
}
