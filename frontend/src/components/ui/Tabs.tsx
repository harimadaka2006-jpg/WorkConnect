import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from './Button'
import { cn } from '../../lib/cn'

/** Horizontal filter chips (radio-like). Scrolls sideways on small screens. */
export function ChipTabs<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: T
  options: Array<{ id: T; label: ReactNode }>
  onChange: (value: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
      {options.map(option => (
        <button
          key={option.id}
          type="button"
          aria-pressed={value === option.id}
          onClick={() => onChange(option.id)}
          className={cn(
            'min-h-10 shrink-0 rounded-full border px-4 text-sm font-semibold',
            value === option.id ? 'border-brand bg-brand text-on-brand' : 'border-line bg-surface-raised text-ink hover:bg-surface-sunken',
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  )
}

/** Page switcher used by every paginated list (backend pages start at 1). */
export function Pager({ page, total, pageSize, busy, onPage }: { page: number; total: number; pageSize: number; busy?: boolean; onPage: (page: number) => void }) {
  const { t } = useTranslation()
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (total <= pageSize) return null
  return (
    <nav aria-label={t('search.pageOf', { page, pages })} className="flex items-center justify-center gap-3">
      <Button variant="secondary" disabled={page <= 1 || busy} onClick={() => onPage(page - 1)}>
        {t('search.previous')}
      </Button>
      <span className="text-sm">{t('search.pageOf', { page, pages })}</span>
      <Button variant="secondary" disabled={page >= pages || busy} onClick={() => onPage(page + 1)}>
        {t('search.next')}
      </Button>
    </nav>
  )
}
