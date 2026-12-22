import { describe, expect, it } from 'vitest'
import { readSearchState, toAiRequest, toBrowseParams, writeSearchState } from './searchParams'

const read = (qs: string, signedIn = true) => readSearchState(new URLSearchParams(qs), signedIn)

describe('search URL state', () => {
  it('falls back to browse mode when signed out', () => {
    expect(read('mode=ai&q=farm', false).mode).toBe('browse')
    expect(read('', true).mode).toBe('ai')
  })

  it('never sends a minimum wage without a pay period (backend 422 rule)', () => {
    const state = read('mode=browse&min_wage=500')
    expect(toBrowseParams(state).min_wage).toBeUndefined()
    expect(toAiRequest({ ...state, q: 'farm' })?.min_wage).toBeNull()
    expect(writeSearchState(state).has('min_wage')).toBe(false)
  })

  it('sends minimum wage together with its pay period', () => {
    const state = read('mode=ai&q=farm&wage_type=daily&min_wage=650')
    expect(toAiRequest(state)).toMatchObject({ query: 'farm', wage_type: 'daily', min_wage: 650, top_k: 20 })
  })

  it('drops wage sorting without a pay period', () => {
    expect(toBrowseParams(read('mode=browse&sort=wage_high')).sort_by).toBe('newest')
    expect(toBrowseParams(read('mode=browse&sort=wage_high&wage_type=monthly')).sort_by).toBe('wage_high')
  })

  it('needs a query before calling AI search', () => {
    expect(toAiRequest(read('mode=ai&q=%20%20'))).toBeNull()
  })

  it('round-trips through the URL', () => {
    const state = read('mode=browse&q=tractor&city=Guntur&category=Agriculture&wage_type=daily&min_wage=500&sort=oldest&page=3')
    expect(read(writeSearchState(state).toString())).toEqual(state)
  })
})

describe('near me', () => {
  it('sends coordinates and radius only in smart search', () => {
    const state = read('mode=ai&q=farm&lat=16.3&lon=80.44&radius=10')
    expect(toAiRequest(state)).toMatchObject({ latitude: 16.3, longitude: 80.44, radius_km: 10 })
    expect(writeSearchState({ ...state, mode: 'browse' }).get('lat')).toBeNull()
  })

  it('ignores out-of-range coordinates and unknown radii', () => {
    const state = read('mode=ai&q=farm&lat=123&lon=80&radius=7')
    expect(toAiRequest(state)).not.toHaveProperty('latitude')
    expect(state.radius).toBe('25')
  })
})
