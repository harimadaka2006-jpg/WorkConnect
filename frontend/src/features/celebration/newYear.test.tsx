import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { NewYearBanner } from './NewYearBanner'
import { newYearPhase, timeToMidnight } from './newYear'

const at = (iso: string) => Date.parse(iso)

describe('New Year dates (India time)', () => {
  it.each([
    ['2026-12-30T23:59:59+05:30', null],
    ['2026-12-31T00:00:00+05:30', 'eve'],
    ['2026-12-31T23:59:59+05:30', 'eve'],
    ['2027-01-01T00:00:00+05:30', 'day'],
    ['2027-01-01T23:59:59+05:30', 'day'],
    ['2027-01-02T00:00:00+05:30', null],
  ])('%s is %s', (iso, phase) => expect(newYearPhase(at(iso))).toBe(phase))

  it('counts down to midnight', () => {
    expect(timeToMidnight(at('2026-12-31T17:58:30+05:30'))).toEqual({ hours: 6, minutes: 1, seconds: 30 })
  })
})

describe('NewYearBanner', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('turns from the countdown to the greeting at midnight, then goes away after 1 January', () => {
    vi.setSystemTime(at('2026-12-31T23:59:58+05:30'))
    render(<NewYearBanner />)
    expect(screen.getByRole('timer')).toHaveTextContent('02')
    act(() => vi.advanceTimersByTime(3000))
    expect(screen.queryByRole('timer')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Happy New Year 2027!' })).toBeInTheDocument()
    vi.setSystemTime(at('2027-01-02T00:00:00+05:30'))
    act(() => vi.advanceTimersByTime(1000))
    expect(screen.queryByRole('heading')).toBeNull()
  })

  it('shows nothing on other days', () => {
    vi.setSystemTime(at('2027-01-05T12:00:00+05:30'))
    const { container } = render(<NewYearBanner />)
    expect(container).toBeEmptyDOMElement()
  })
})
