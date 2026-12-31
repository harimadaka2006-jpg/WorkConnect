import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PartyPopper } from 'lucide-react'
import { Fireworks, SKY } from './Fireworks'
import { newYearPhase, timeToMidnight, type NewYearPhase } from './newYear'

const LIGHTS = ['#ffd76a', '#ff7b7b', '#7be0a8', '#8fb8ff', '#f3a0ff']

/** Bursts and stars that stay in the sky when no show is running: [left %, top px, size px, colour]. */
const BURSTS: [number, number, number, string][] = [
  [16, 60, 62, '#ffd76a'],
  [50, 48, 50, '#f3a0ff'],
  [83, 62, 68, '#7be0a8'],
]
const STARS = [[6, 40], [29, 34], [34, 84], [41, 62], [62, 78], [67, 36], [95, 34], [97, 92], [4, 92]]

function NightSky() {
  return (
    <div aria-hidden className="absolute inset-x-0 top-0" style={{ height: SKY }}>
      {STARS.map(([left, top]) => (
        <span key={`${left}-${top}`} className="absolute size-0.5 rounded-full bg-white/80" style={{ left: `${left}%`, top }} />
      ))}
      {BURSTS.map(([left, top, size, colour]) => (
        <svg
          key={left}
          viewBox="-50 -50 100 100"
          className="absolute -translate-x-1/2 -translate-y-1/2"
          style={{ left: `${left}%`, top, width: size, height: size }}
          stroke={colour}
          strokeLinecap="round"
        >
          {Array.from({ length: 16 }, (_, i) => (
            <g key={i} transform={`rotate(${i * 22.5})`}>
              <line x1="0" y1="-16" x2="0" y2={i % 2 ? -34 : -42} strokeWidth="2.5" opacity="0.75" />
              <circle cx="0" cy={i % 2 ? -41 : -48} r="1.6" fill={colour} stroke="none" />
            </g>
          ))}
        </svg>
      ))}
    </div>
  )
}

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
  // The number of the show that is running; 0 when the sky is quiet.
  const [show, setShow] = useState(0)
  const [calm] = useState(() => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
  const phase = newYearPhase(now)

  useEffect(() => {
    if (!phase) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [phase])

  // Also runs when the countdown reaches midnight with the page open.
  useEffect(() => {
    if (phase && !calm && firstTime(phase)) setShow(n => n + 1)
  }, [phase, calm])

  if (!phase) return null
  return (
    <section
      aria-labelledby="new-year-title"
      className="relative overflow-hidden rounded-3xl bg-linear-to-br from-[#15123d] to-[#4a1d63] px-5 pb-6 text-white sm:px-8"
      style={{ paddingTop: SKY + 8 }}
    >
      {show > 0 ? <Fireworks key={show} onDone={() => setShow(0)} /> : <NightSky />}
      <div aria-hidden className="absolute inset-x-0 top-0 flex justify-around border-t-2 border-white/25">
        {Array.from({ length: 14 }, (_, i) => (
          <span
            key={i}
            className="h-4 w-2.5 animate-pulse rounded-b-full"
            style={{ background: LIGHTS[i % LIGHTS.length], animationDelay: `${(i % 4) * 0.5}s` }}
          />
        ))}
      </div>
      <div className="relative flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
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
            onClick={() => setShow(n => n + 1)}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-linear-to-b from-[#ffe9a3] to-[#ffc93c] px-5 font-bold text-[#15123d] shadow-[0_0_18px_rgb(255_215_106/0.45)] hover:from-[#fff3c9] hover:to-[#ffd76a]"
          >
            <PartyPopper aria-hidden className="size-5" />
            {t('newYear.celebrate')}
          </button>
        )}
      </div>
    </section>
  )
}
