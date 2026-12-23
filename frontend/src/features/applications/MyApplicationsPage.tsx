import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ClipboardList } from 'lucide-react'
import type { ApplicationStatus } from '../../services/api/endpoints'
import type { ApplicationResponse } from '../../types/contracts'
import { useMyApplications, useWithdraw, WITHDRAWABLE } from './queries'
import { ApplicationStatusBadge } from './StatusBadge'
import { MyWorkTabs } from './MyWork'
import { JobWage } from '../jobs/JobCard'
import { jobPlace } from '../jobs/jobPlace'
import { MyPhoneNotice, SharedPhone } from '../common/SharedPhone'
import { Alert, Card, EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { ChipTabs, Pager } from '../../components/ui/Tabs'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { formatDate } from '../../lib/format'

const FILTERS: Array<ApplicationStatus | ''> = ['', 'pending', 'shortlisted', 'accepted', 'rejected', 'withdrawn']

function ApplicationCard({ application }: { application: ApplicationResponse }) {
  const { job, job_state: jobState } = application
  const { t, i18n } = useTranslation()
  const withdraw = useWithdraw()
  const [confirm, setConfirm] = useState(false)
  return (
    <Card as="article" className="space-y-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        {job ? (
          <Link to={`/jobs/${job.id}`} className="text-lg font-bold hover:underline">
            {job.title}
          </Link>
        ) : (
          <p className="text-lg font-bold">{t('myWork.jobNumber', { id: application.job_id })}</p>
        )}
        <ApplicationStatusBadge status={application.status} />
      </div>
      {job && (
        <div className="flex flex-wrap items-center gap-x-3 text-sm text-ink-muted">
          <JobWage job={job} />
          <span>{jobPlace(job)}</span>
        </div>
      )}
      {jobState !== 'open' && <p className="text-sm font-medium">{t(`myWork.jobState.${jobState}`)}</p>}
      <p className="text-sm text-ink-muted">{t('apply.appliedOn', { date: formatDate(application.created_at, i18n.resolvedLanguage ?? 'en') })}</p>
      {application.status === 'accepted' && <SharedPhone of="employer" phone={application.employer_phone} />}
      {application.employer_note && (
        <p className="rounded-lg bg-surface-sunken p-2 text-sm">
          <span className="font-semibold">{t('applications.employerNote')}</span> {application.employer_note}
        </p>
      )}
      {withdraw.isError && <Alert tone="danger">{apiErrorMessage(withdraw.error, t)}</Alert>}
      {WITHDRAWABLE.has(application.status) && (
        <Button size="sm" variant="secondary" onClick={() => setConfirm(true)}>
          {t('applications.withdraw')}
        </Button>
      )}
      <ConfirmDialog
        open={confirm}
        title={t('applications.withdrawConfirm')}
        confirmLabel={t('applications.withdraw')}
        cancelLabel={t('common.cancel')}
        busy={withdraw.isPending}
        onCancel={() => setConfirm(false)}
        onConfirm={() => withdraw.mutate(application.id, { onSettled: () => setConfirm(false) })}
      >
        {t('applications.withdrawHelp')}
      </ConfirmDialog>
    </Card>
  )
}

export function MyApplicationsPage() {
  const { t } = useTranslation()
  const [status, setStatus] = useState<ApplicationStatus | ''>('')
  const [page, setPage] = useState(1)
  const list = useMyApplications(status, page)
  const items = list.data?.items ?? []
  return (
    <div className="space-y-4">
      <PageHeader title={t('nav.myWork')} />
      <MyWorkTabs />
      <ChipTabs
        label={t('myWork.filter')}
        value={status}
        onChange={value => {
          setStatus(value)
          setPage(1)
        }}
        options={FILTERS.map(id => ({ id, label: id ? t(`applications.status.${id}`) : t('myWork.all') }))}
      />
      {list.isPending && <Skeleton className="h-32 w-full" />}
      {list.isError && (
        <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void list.refetch()}>{t('auth.retry')}</Button>}>
          {apiErrorMessage(list.error, t)}
        </Alert>
      )}
      {list.data && items.length === 0 && (
        <EmptyState icon={<ClipboardList aria-hidden className="size-8" />} title={t('myWork.noApplications')}>
          <Link to="/search" className="font-semibold text-brand underline">{t('myWork.findWork')}</Link>
        </EmptyState>
      )}
      {items.some(a => a.status === 'accepted') && <MyPhoneNotice when="hired" />}
      <div className="space-y-3">
        {items.map(application => (
          <ApplicationCard key={application.id} application={application} />
        ))}
      </div>
      {list.data && <Pager page={page} total={list.data.total} pageSize={20} busy={list.isFetching} onPage={setPage} />}
    </div>
  )
}
