import type { ReactNode } from 'react'
import { AlertTriangle, Info, Loader2, XCircle } from 'lucide-react'
import { cn } from '../../lib/cn'

type Tone = 'info' | 'warning' | 'danger'
const TONES: Record<Tone, string> = {
  info: 'bg-brand-soft text-ink border-brand/30',
  warning: 'bg-warning-soft text-ink border-warning/40',
  danger: 'bg-danger-soft text-ink border-danger/40',
}
const ICONS = { info: Info, warning: AlertTriangle, danger: XCircle }

export function Alert({ tone = 'info', children, action, className }: { tone?: Tone; children: ReactNode; action?: ReactNode; className?: string }) {
  const Icon = ICONS[tone]
  return (
    <div
      role={tone === 'danger' ? 'alert' : 'status'}
      className={cn('flex flex-wrap items-start gap-3 rounded-xl border p-3 text-sm', TONES[tone], className)}
    >
      <Icon aria-hidden className={cn('mt-0.5 size-5 shrink-0', tone === 'danger' ? 'text-danger' : tone === 'warning' ? 'text-warning' : 'text-brand')} />
      <div className="min-w-0 flex-1">{children}</div>
      {action}
    </div>
  )
}

export function Spinner({ label }: { label: string }) {
  return (
    <div role="status" className="flex items-center gap-3 py-6 text-ink-muted">
      <Loader2 aria-hidden className="size-5 animate-spin" />
      <span>{label}</span>
    </div>
  )
}

export function EmptyState({ icon, title, children }: { icon?: ReactNode; title: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-line bg-surface-raised px-6 py-10 text-center">
      {icon && <div className="text-brand">{icon}</div>}
      <p className="text-base font-semibold text-ink">{title}</p>
      {children && <div className="max-w-md text-sm text-ink-muted">{children}</div>}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn('animate-pulse rounded-lg bg-surface-sunken', className)} />
}

export function Card({
  children,
  className,
  as: Tag = 'section',
  'data-testid': testId,
}: {
  children: ReactNode
  className?: string
  as?: 'section' | 'article' | 'div'
  'data-testid'?: string
}) {
  return (
    <Tag data-testid={testId} className={cn('rounded-2xl border border-line bg-surface-raised p-4 sm:p-5', className)}>
      {children}
    </Tag>
  )
}

type BadgeTone = 'neutral' | 'brand' | 'warning' | 'danger' | 'success'
const BADGE: Record<BadgeTone, string> = {
  neutral: 'bg-surface-sunken text-ink-muted',
  brand: 'bg-brand-soft text-brand-strong',
  success: 'bg-brand text-on-brand',
  warning: 'bg-warning-soft text-warning',
  danger: 'bg-danger-soft text-danger',
}

export function Badge({ tone = 'neutral', children, className }: { tone?: BadgeTone; children: ReactNode; className?: string }) {
  return (
    <span className={cn('inline-flex w-fit items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold', BADGE[tone], className)}>
      {children}
    </span>
  )
}

export function PageHeader({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-2xl font-bold">{title}</h1>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </div>
  )
}
