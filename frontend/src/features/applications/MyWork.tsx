import { NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { cn } from '../../lib/cn'

/** "My applications" / "My posted jobs" switch shared by both My Work screens. */
export function MyWorkTabs() {
  const { t } = useTranslation()
  const tab = ({ isActive }: { isActive: boolean }) =>
    cn('flex min-h-11 flex-1 items-center justify-center rounded-lg px-4 text-sm font-semibold', isActive ? 'bg-brand text-on-brand' : 'text-ink hover:bg-surface-sunken')
  return (
    <nav aria-label={t('nav.myWork')} className="flex rounded-xl border border-line bg-surface-raised p-1">
      <NavLink to="/my-work" end className={tab}>
        {t('myWork.applications')}
      </NavLink>
      <NavLink to="/my-work/postings" className={tab}>
        {t('myWork.postings')}
      </NavLink>
    </nav>
  )
}
