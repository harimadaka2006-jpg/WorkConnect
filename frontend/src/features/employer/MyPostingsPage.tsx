import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { BriefcaseBusiness, PlusCircle } from 'lucide-react'
import type { JobStatus } from '../../services/api/endpoints'
import type { JobResponse } from '../../types/contracts'
import { useMyPostings, usePostingActions } from './queries'
import { closingDateToIso } from './jobForm'
import { JobStatusBadge, ModerationBadge } from './badges'
import { MyWorkTabs } from '../applications/MyWork'
import { JobWage } from '../jobs/JobCard'
import { jobPlace } from '../jobs/jobPlace'
import { Alert, Card, EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/Field'
import { ChipTabs, Pager } from '../../components/ui/Tabs'
import { Modal } from '../../components/ui/Modal'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { formatDate } from '../../lib/format'

const FILTERS: Array<JobStatus | ''> = ['', 'draft', 'open', 'closed', 'filled', 'cancelled']
type StatusAction = 'closed' | 'cancelled' | 'filled'

function PublishDialog({ job, onClose }: { job: JobResponse; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const { publish } = usePostingActions()
  const [date, setDate] = useState('')
  const iso = date ? closingDateToIso(date) : null
  const invalid = date !== '' && iso === null
  return (
    <Modal
      open
      title={t('postings.publishTitle')}
      busy={publish.isPending}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={publish.isPending}>
            {t('common.cancel')}
          </Button>
          <Button loading={publish.isPending} disabled={invalid} onClick={() => publish.mutate({ jobId: job.id, expiresAt: iso }, { onSuccess: onClose })}>
            {t('postings.publish')}
          </Button>
        </>
      }
    >
      <p className="font-semibold">{job.title}</p>
      <p className="text-sm text-ink-muted">{t('postings.publishHelp')}</p>
      <TextField
        label={t('post.closes')}
        hint={job.expires_at ? t('postings.keepClosing', { date: formatDate(job.expires_at, i18n.resolvedLanguage ?? 'en') }) : t('post.closesHint')}
        type="date"
        value={date}
        error={invalid ? t('validation.futureDate') : undefined}
        onChange={e => setDate(e.target.value)}
      />
      {publish.isError && <Alert tone="danger">{apiErrorMessage(publish.error, t)}</Alert>}
    </Modal>
  )
}

function PostingCard({ job, onPublish, onStatus }: { job: JobResponse; onPublish: () => void; onStatus: (status: StatusAction) => void }) {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? 'en'
  const draft = job.status === 'draft'
  const editable = draft || job.status === 'open'
  const hasApplicants = job.status !== 'draft' && job.status !== 'cancelled'
  return (
    <Card as="article" className="space-y-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 className="text-lg font-bold">{job.title}</h2>
        <div className="flex flex-wrap gap-1">
          <JobStatusBadge status={job.status} />
          {draft && <ModerationBadge status={job.moderation_status} />}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 text-sm text-ink-muted">
        <JobWage job={job} />
        <span>{jobPlace(job)}</span>
        <span>{t('job.workersRequired', { count: job.workers_required })}</span>
      </div>
      <p className="text-sm text-ink-muted">
        {job.published_at ? t('job.posted', { date: formatDate(job.published_at, lang) }) : t('postings.created', { date: formatDate(job.created_at, lang) })}
        {job.expires_at && ` · ${t('job.expires', { date: formatDate(job.expires_at, lang) })}`}
      </p>
      {draft && job.moderation_status === 'pending' && <p className="text-sm">{t('postings.waitingReview')}</p>}
      {draft && job.moderation_status === 'approved' && <p className="text-sm font-semibold text-brand">{t('postings.readyToPublish')}</p>}
      {draft && (job.moderation_status === 'flagged' || job.moderation_status === 'rejected') && (
        <Alert tone={job.moderation_status === 'rejected' ? 'danger' : 'warning'}>
          <p>{t(`postings.${job.moderation_status}Help`)}</p>
          {job.moderation_reason && (
            <p>
              <span className="font-semibold">{t('postings.reason')}</span> {job.moderation_reason}
            </p>
          )}
        </Alert>
      )}
      <div className="flex flex-wrap gap-2 pt-1">
        {draft && job.moderation_status === 'approved' && <Button size="sm" onClick={onPublish}>{t('postings.publishNow')}</Button>}
        {hasApplicants && (
          <Link to={`/my-work/postings/${job.id}/applicants`} className="inline-flex min-h-9 items-center rounded-xl bg-brand px-3 text-sm font-semibold text-on-brand hover:bg-brand-strong">
            {t('postings.viewApplicants')}
          </Link>
        )}
        {editable && (
          <Link to={`/my-work/postings/${job.id}/edit`} className="inline-flex min-h-9 items-center rounded-xl border border-line px-3 text-sm font-semibold hover:bg-surface-sunken">
            {t('postings.edit')}
          </Link>
        )}
        {job.status === 'open' && (
          <>
            <Button size="sm" variant="secondary" onClick={() => onStatus('filled')}>{t('postings.markFilled')}</Button>
            <Button size="sm" variant="secondary" onClick={() => onStatus('closed')}>{t('postings.close')}</Button>
          </>
        )}
        {editable && <Button size="sm" variant="ghost" onClick={() => onStatus('cancelled')}>{t('postings.cancelJob')}</Button>}
      </div>
    </Card>
  )
}

export function MyPostingsPage() {
  const { t } = useTranslation()
  const location = useLocation()
  const notice = (location.state as { notice?: string } | null)?.notice
  const [status, setStatus] = useState<JobStatus | ''>('')
  const [page, setPage] = useState(1)
  const list = useMyPostings(status, page)
  const { setStatus: changeStatus } = usePostingActions()
  const [publishing, setPublishing] = useState<JobResponse | null>(null)
  const [pending, setPending] = useState<{ job: JobResponse; status: StatusAction } | null>(null)
  return (
    <div className="space-y-4">
      <PageHeader title={t('nav.myWork')}>
        <Link to="/post" className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-brand px-4 font-semibold text-on-brand hover:bg-brand-strong">
          <PlusCircle aria-hidden className="size-5" />
          {t('nav.postJob')}
        </Link>
      </PageHeader>
      <MyWorkTabs />
      {notice && <Alert tone="info">{t(`postings.notice.${notice}`)}</Alert>}
      <ChipTabs
        label={t('myWork.filter')}
        value={status}
        onChange={value => {
          setStatus(value)
          setPage(1)
        }}
        options={FILTERS.map(id => ({ id, label: id ? t(`postings.status.${id}`) : t('myWork.all') }))}
      />
      {list.isPending && <Skeleton className="h-32 w-full" />}
      {list.isError && (
        <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void list.refetch()}>{t('auth.retry')}</Button>}>
          {apiErrorMessage(list.error, t)}
        </Alert>
      )}
      {changeStatus.isError && <Alert tone="danger">{apiErrorMessage(changeStatus.error, t)}</Alert>}
      {list.data && list.data.items.length === 0 && (
        <EmptyState icon={<BriefcaseBusiness aria-hidden className="size-8" />} title={t('postings.empty')}>
          <Link to="/post" className="font-semibold text-brand underline">{t('nav.postJob')}</Link>
        </EmptyState>
      )}
      <div className="space-y-3">
        {list.data?.items.map(job => (
          <PostingCard key={job.id} job={job} onPublish={() => setPublishing(job)} onStatus={s => setPending({ job, status: s })} />
        ))}
      </div>
      {list.data && <Pager page={page} total={list.data.total} pageSize={20} busy={list.isFetching} onPage={setPage} />}
      {publishing && <PublishDialog job={publishing} onClose={() => setPublishing(null)} />}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? t(`postings.confirm.${pending.status}`) : ''}
        confirmLabel={pending ? t(`postings.confirmAction.${pending.status}`) : ''}
        cancelLabel={t('common.cancel')}
        busy={changeStatus.isPending}
        onCancel={() => setPending(null)}
        onConfirm={() => pending && changeStatus.mutate({ jobId: pending.job.id, status: pending.status }, { onSettled: () => setPending(null) })}
      >
        {pending && (
          <>
            <span className="font-semibold">{pending.job.title}</span> · {t('postings.finalHelp')}
          </>
        )}
      </ConfirmDialog>
    </div>
  )
}
