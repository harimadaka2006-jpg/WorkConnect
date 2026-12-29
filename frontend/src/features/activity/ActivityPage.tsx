import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Activity, Search } from 'lucide-react'
import { useInteractions, useSearchHistory, type InteractionType } from '../engagement/queries'
import { Alert, EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { ChipTabs, Pager } from '../../components/ui/Tabs'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { PrivacyLink } from '../privacy/PrivacyLink'
import { localeFor } from '../../lib/format'

const TYPES: Array<InteractionType | ''> = ['', 'view', 'click', 'save', 'apply', 'dismiss', 'withdraw']

function when(iso: string, language: string) {
  const date = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`)
  return new Intl.DateTimeFormat(localeFor(language), { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

function SearchHistory() {
  const { t, i18n } = useTranslation()
  const [page, setPage] = useState(1)
  const list = useSearchHistory(page)
  if (list.isPending) return <Skeleton className="h-40 w-full" />
  if (list.isError) return <Alert tone="danger">{apiErrorMessage(list.error, t)}</Alert>
  if (!list.data.items.length) return <EmptyState icon={<Search aria-hidden className="size-8" />} title={t('activity.noSearches')} />
  return (
    <>
      <ul className="divide-y divide-line rounded-2xl border border-line bg-surface-raised">
        {list.data.items.map(item => (
          <li key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <span className="min-w-0 flex-1">
              <Link to={`/search?mode=ai&q=${encodeURIComponent(item.search_query ?? '')}`} className="font-semibold hover:underline">
                {item.search_query}
              </Link>
              <span className="block text-xs text-ink-muted">
                {t(`activity.types.${item.interaction_type}`)} · {when(item.created_at, i18n.resolvedLanguage ?? 'en')}
              </span>
            </span>
          </li>
        ))}
      </ul>
      <Pager page={page} total={list.data.total} pageSize={20} busy={list.isFetching} onPage={setPage} />
    </>
  )
}

function JobActivity() {
  const { t, i18n } = useTranslation()
  const [type, setType] = useState<InteractionType | ''>('')
  const [page, setPage] = useState(1)
  const list = useInteractions(type, page)
  return (
    <div className="space-y-3">
      <ChipTabs
        label={t('myWork.filter')}
        value={type}
        onChange={value => {
          setType(value)
          setPage(1)
        }}
        options={TYPES.map(id => ({ id, label: id ? t(`activity.types.${id}`) : t('myWork.all') }))}
      />
      {list.isPending && <Skeleton className="h-40 w-full" />}
      {list.isError && <Alert tone="danger">{apiErrorMessage(list.error, t)}</Alert>}
      {list.data && !list.data.items.length && <EmptyState icon={<Activity aria-hidden className="size-8" />} title={t('activity.empty')} />}
      {list.data && list.data.items.length > 0 && (
        <ul className="divide-y divide-line rounded-2xl border border-line bg-surface-raised">
          {list.data.items.map(item => (
            <li key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
              <span className="min-w-0 flex-1">
                <span className="font-semibold">{t(`activity.types.${item.interaction_type}`)}</span>{' '}
                {item.job_id ? (
                  <Link to={`/jobs/${item.job_id}`} className="text-brand underline">
                    {t('myWork.jobNumber', { id: item.job_id })}
                  </Link>
                ) : (
                  item.search_query
                )}
                <span className="block text-xs text-ink-muted">{when(item.created_at, i18n.resolvedLanguage ?? 'en')}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
      {list.data && <Pager page={page} total={list.data.total} pageSize={20} busy={list.isFetching} onPage={setPage} />}
    </div>
  )
}

export function ActivityPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<'jobs' | 'searches'>('jobs')
  return (
    <div className="max-w-2xl space-y-4">
      <PageHeader title={t('nav.activity')} />
      <p className="text-sm text-ink-muted">{t('activity.why')} <PrivacyLink /></p>
      <ChipTabs
        label={t('nav.activity')}
        value={tab}
        onChange={setTab}
        options={[
          { id: 'jobs', label: t('activity.jobsTab') },
          { id: 'searches', label: t('activity.searchesTab') },
        ]}
      />
      {tab === 'jobs' ? <JobActivity /> : <SearchHistory />}
    </div>
  )
}
