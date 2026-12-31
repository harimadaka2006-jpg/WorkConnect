import { useEffect, useRef } from 'react'

const COLOURS = ['#f5b301', '#e5383b', '#2fa36b', '#3a86ff', '#c13fd0', '#ff7b00']
const SHOW_MS = 6000
const LAUNCH_MS = 4600

interface Spark { x: number; y: number; vx: number; vy: number; age: number; life: number; colour: string }

/** A short fireworks show over the page. It never takes clicks and stops by itself. */
export function Fireworks({ onDone }: { onDone: () => void }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const done = useRef(onDone)
  useEffect(() => {
    done.current = onDone
  }, [onDone])

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) {
      done.current()
      return
    }
    const width = window.innerWidth
    const height = window.innerHeight
    const ratio = Math.min(window.devicePixelRatio || 1, 2)
    canvas.width = width * ratio
    canvas.height = height * ratio
    ctx.scale(ratio, ratio)
    ctx.lineCap = 'round'

    // Fewer sparks on phones, so cheap ones keep up.
    const perBurst = width < 640 ? 36 : 64
    const reach = Math.min(width, height) * 0.45
    let sparks: Spark[] = []
    let frame = 0
    let start = 0
    let last = 0
    let nextBurst = 0

    function burst() {
      const x = width * (0.12 + Math.random() * 0.76)
      const y = height * (0.12 + Math.random() * 0.45)
      const colour = COLOURS[Math.floor(Math.random() * COLOURS.length)]
      for (let i = 0; i < perBurst; i++) {
        const angle = (i / perBurst) * Math.PI * 2
        const speed = reach * (0.35 + Math.random() * 0.65)
        sparks.push({ x, y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, age: 0, life: 0.9 + Math.random() * 0.6, colour })
      }
    }

    function draw(now: number) {
      if (!start) start = last = now
      const elapsed = now - start
      const dt = Math.min((now - last) / 1000, 0.05)
      last = now
      if (elapsed >= SHOW_MS) {
        done.current()
        return
      }
      if (elapsed >= nextBurst && elapsed < LAUNCH_MS) {
        burst()
        nextBurst = elapsed + 280 + Math.random() * 260
      }
      ctx!.clearRect(0, 0, width, height)
      sparks = sparks.filter(s => (s.age += dt) < s.life)
      for (const s of sparks) {
        const drag = Math.exp(-1.8 * dt)
        s.vx *= drag
        s.vy = s.vy * drag + 90 * dt
        s.x += s.vx * dt
        s.y += s.vy * dt
        ctx!.globalAlpha = 1 - s.age / s.life
        ctx!.strokeStyle = s.colour
        ctx!.lineWidth = 3
        ctx!.beginPath()
        ctx!.moveTo(s.x - s.vx * 0.06, s.y - s.vy * 0.06)
        ctx!.lineTo(s.x, s.y)
        ctx!.stroke()
      }
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [])

  return <canvas ref={ref} aria-hidden data-testid="fireworks" className="pointer-events-none fixed inset-0 z-40 size-full" />
}
