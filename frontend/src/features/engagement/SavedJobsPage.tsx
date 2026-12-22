import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Bookmark } from 'lucide-react'
import { useSavedJobs, useToggleSaved } from './queries'
import { JobCard, JobGrid, JobGridSkeleton } from '../jobs/JobCard'
import { Alert, EmptyState, PageHeader } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { Pager } from '../../components/ui/Tabs'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { formatDate } from '../../lib/format'

function UnavailableCard({ jobId, savedAt }: { jobId: number; savedAt: string }) {
  const { t, i18n } = useTranslation()
  const remove = useToggleSaved(jobId)
  return (
    <article className="flex h-full flex-col gap-2 rounded-2xl border border-dashed border-line bg-surface-sunken p-4" data-testid="saved-unavailable">
      <p className="font-bold">{t('saved.unavailableTitle')}</p>
      <p className="text-sm text-ink-muted">{t('saved.unavailableBody')}</p>
      <p className="text-xs text-ink-muted">{t('saved.savedOn', { date: formatDate(savedAt, i18n.resolvedLanguage ?? 'en') })}</p>
      <Button size="sm" variant="secondary" className="mt-auto w-fit" loading={remove.isPending} onClick={() => remove.mutate(false)}>
        {t('saved.remove')}
      </Button>
    </article>
  )
}

export function SavedJobsPage() {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const saved = useSavedJobs(page)
  return (
    <div className="space-y-5">
      <PageHeader title={saved.data ? t('saved.titleCount', { count: saved.data.total }) : t('nav.saved')} />
      {saved.isPending && <JobGridSkeleton />}
      {saved.isError && (
        <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void saved.refetch()}>{t('auth.retry')}</Button>}>
          {apiErrorMessage(saved.error, t)}
        </Alert>
      )}
      {saved.data &&
        (saved.data.items.length ? (
          <JobGrid>
            {saved.data.items.map(item =>
              item.available && item.job ? (
                <JobCard key={item.job_id} job={item.job} source="saved_jobs" />
              ) : (
                <UnavailableCard key={item.job_id} jobId={item.job_id} savedAt={item.saved_at} />
              ),
            )}
          </JobGrid>
        ) : (
          <EmptyState icon={<Bookmark aria-hidden className="size-8" />} title={t('saved.empty')}>
            {t('saved.emptyHint')}
          </EmptyState>
        ))}
      {saved.data && <Pager page={page} total={saved.data.total} pageSize={20} busy={saved.isFetching} onPage={setPage} />}
    </div>
  )
}
