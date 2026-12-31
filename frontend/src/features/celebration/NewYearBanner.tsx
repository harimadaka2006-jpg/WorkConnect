import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PartyPopper } from 'lucide-react'
import { Fireworks } from './Fireworks'
import { newYearPhase, timeToMidnight, type NewYearPhase } from './newYear'

const LIGHTS = ['#ffd76a', '#ff7b7b', '#7be0a8', '#8fb8ff', '#f3a0ff']

/** Fireworks play by themselves once per visit for each phase, so coming back to Home stays calm. */
function firstTime(phase: NewYearPhase): boolean {
  const key = `wc.newYear2027.${phase}`
  try {
    if (window.sessionStorage.getItem(key)) return false
    window.sessionStorage.setItem(key, '1')
    return true
  } catch {
    return false
  }
}

function Countdown({ now }: { now: number }) {
  const { t } = useTranslation()
  const left = timeToMidnight(now)
  return (
    <div role="timer" aria-label={t('newYear.countdown')} className="flex gap-2">
      {(['hours', 'minutes', 'seconds'] as const).map(unit => (
        <div key={unit} className="min-w-18 rounded-xl bg-white/10 px-2 py-2 text-center">
          <div className="text-2xl font-extrabold tabular-nums text-[#ffd76a]">{String(left[unit]).padStart(2, '0')}</div>
          <div className="text-xs">{t(`newYear.${unit}`)}</div>
        </div>
      ))}
    </div>
  )
}

export function NewYearBanner() {
  const { t } = useTranslation()
  const [now, setNow] = useState(() => Date.now())
  const [playing, setPlaying] = useState(false)
  const [calm] = useState(() => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
  const phase = newYearPhase(now)

  useEffect(() => {
    if (!phase) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [phase])

  // Also runs when the countdown reaches midnight with the page open.
  useEffect(() => {
    if (phase && !calm && firstTime(phase)) setPlaying(true)
  }, [phase, calm])

  if (!phase) return null
  return (
    <section
      aria-labelledby="new-year-title"
      className="relative overflow-hidden rounded-3xl bg-linear-to-br from-[#15123d] to-[#4a1d63] px-5 pb-6 pt-10 text-white sm:px-8"
    >
      <div aria-hidden className="absolute inset-x-0 top-0 flex justify-around border-t-2 border-white/25">
        {Array.from({ length: 14 }, (_, i) => (
          <span
            key={i}
            className="h-4 w-2.5 animate-pulse rounded-b-full"
            style={{ background: LIGHTS[i % LIGHTS.length], animationDelay: `${(i % 4) * 0.5}s` }}
          />
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
        <div className="min-w-0 space-y-1">
          <h2 id="new-year-title" className="text-2xl font-extrabold text-[#ffd76a] sm:text-3xl">
            {t(`newYear.${phase}Title`)}
          </h2>
          <p>{t(`newYear.${phase}Text`)}</p>
        </div>
        {phase === 'eve' && <Countdown now={now} />}
        {!calm && (
          <button
            type="button"
            onClick={() => setPlaying(true)}
            disabled={playing}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-[#ffd76a] px-4 font-semibold text-[#15123d] hover:bg-[#ffe394] disabled:opacity-60"
          >
            <PartyPopper aria-hidden className="size-5" />
            {t('newYear.celebrate')}
          </button>
        )}
      </div>
      {playing && <Fireworks onDone={() => setPlaying(false)} />}
    </section>
  )
}
