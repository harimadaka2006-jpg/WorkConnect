import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useCategories } from './queries'
import { categoryLabel } from './categoryLabel'
import { Skeleton } from '../../components/ui/Feedback'

export function CategoryChips() {
  const { t } = useTranslation()
  const categories = useCategories()
  if (categories.isPending) {
    return (
      <div className="flex flex-wrap gap-2">
        {Array.from({ length: 8 }, (_, i) => (
          <Skeleton key={i} className="h-11 w-32 rounded-full" />
        ))}
      </div>
    )
  }
  if (categories.isError || !categories.data.length) return null
  return (
    <ul className="flex flex-wrap gap-2">
      {categories.data.map(name => (
        <li key={name}>
          <Link
            to={`/search?mode=browse&category=${encodeURIComponent(name)}`}
            className="inline-flex min-h-11 items-center rounded-full border border-line bg-surface-raised px-4 text-sm font-semibold hover:border-brand hover:bg-brand-soft"
          >
            {categoryLabel(t, name)}
          </Link>
        </li>
      ))}
    </ul>
  )
}
