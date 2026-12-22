import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, Users } from 'lucide-react'
import type { ApplicationStatus } from '../../services/api/endpoints'
import type { ApplicationReviewRequest, EmployerApplicationResponse } from '../../types/contracts'
import { useApplicants, useRecruitment, useReview } from './queries'
import { ApplicationStatusBadge } from '../applications/StatusBadge'
import { MyPhoneNotice, SharedPhone } from '../common/SharedPhone'
import { Alert, Card, EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { TextAreaField } from '../../components/ui/Field'
import { ChipTabs, Pager } from '../../components/ui/Tabs'
import { Modal } from '../../components/ui/Modal'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { formatDate } from '../../lib/format'

type Decision = ApplicationReviewRequest['status']
const FILTERS: Array<ApplicationStatus | ''> = ['', 'pending', 'shortlisted', 'accepted', 'rejected', 'withdrawn']
/** Mirrors the backend's allowed employer transitions. */
const NEXT: Record<ApplicationStatus, Decision[]> = {
  pending: ['shortlisted', 'accepted', 'rejected'],
  shortlisted: ['accepted', 'rejected'],
  accepted: [],
  rejected: [],
  withdrawn: [],
}

function ReviewDialog({ jobId, application, decision, onClose }: { jobId: number; application: EmployerApplicationResponse; decision: Decision; onClose: () => void }) {
  const { t } = useTranslation()
  const review = useReview(jobId)
  const [note, setNote] = useState(application.employer_note ?? '')
  return (
    <Modal
      open
      title={t(`applicants.confirm.${decision}`, { name: application.applicant_name })}
      busy={review.isPending}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={review.isPending}>
            {t('common.cancel')}
          </Button>
          <Button
            variant={decision === 'rejected' ? 'danger' : 'primary'}
            loading={review.isPending}
            onClick={() =>
              review.mutate(
                { applicationId: application.id, body: { status: decision, employer_note: note.trim() || null } },
                { onSuccess: onClose },
              )
            }
          >
            {t(`applicants.action.${decision}`)}
          </Button>
        </>
      }
    >
      {decision !== 'shortlisted' && <p className="text-sm text-ink-muted">{t('applicants.final')}</p>}
      {decision === 'accepted' && <MyPhoneNotice when="accepting" />}
      <TextAreaField label={t('applicants.note')} hint={t('applicants.noteHint')} maxLength={2000} showCount value={note} onChange={e => setNote(e.target.value)} />
      {review.isError && <Alert tone="danger">{apiErrorMessage(review.error, t)}</Alert>}
    </Modal>
  )
}

export function ApplicantsPage() {
  const { t, i18n } = useTranslation()
  const { jobId } = useParams()
  const id = Number(jobId)
  const [status, setStatus] = useState<ApplicationStatus | ''>('')
  const [page, setPage] = useState(1)
  const summary = useRecruitment(id)
  const list = useApplicants(id, status, page)
  const [reviewing, setReviewing] = useState<{ application: EmployerApplicationResponse; decision: Decision } | null>(null)
  const s = summary.data
  const counts: Partial<Record<ApplicationStatus | '', number>> = s
    ? { '': s.total_applications, pending: s.pending, shortlisted: s.shortlisted, accepted: s.accepted, rejected: s.rejected, withdrawn: s.withdrawn }
    : {}
  const hiringDone = s?.hiring_complete ?? false

  return (
    <div className="space-y-4">
      <Link to="/my-work/postings" className="inline-flex min-h-11 items-center gap-2 font-semibold text-brand">
        <ArrowLeft aria-hidden className="size-4" />
        {t('myWork.postings')}
      </Link>
      <PageHeader title={s?.job_title ?? t('applicants.title')} />
      {summary.isError && <Alert tone="danger">{apiErrorMessage(summary.error, t)}</Alert>}
      {s && (
        <Card className="flex flex-wrap items-center gap-x-6 gap-y-2" data-testid="recruitment">
          <p className="font-semibold">{t('applicants.hired', { accepted: s.accepted, required: s.workers_required })}</p>
          <p className="text-sm text-ink-muted">{hiringDone ? t('applicants.complete') : t('applicants.remaining', { count: s.remaining_positions })}</p>
          <p className="text-sm text-ink-muted">{t(`postings.status.${s.job_status}`, { defaultValue: s.job_status })}</p>
        </Card>
      )}
      {!!s?.accepted && <MyPhoneNotice when="hired" />}
      <ChipTabs
        label={t('myWork.filter')}
        value={status}
        onChange={value => {
          setStatus(value)
          setPage(1)
        }}
        options={FILTERS.map(f => ({
          id: f,
          label: `${f ? t(`applications.status.${f}`) : t('myWork.all')}${counts[f] !== undefined ? ` · ${counts[f]}` : ''}`,
        }))}
      />
      <p className="text-sm text-ink-muted">{t('applicants.privacy')}</p>
      {list.isPending && <Skeleton className="h-32 w-full" />}
      {list.isError && <Alert tone="danger">{apiErrorMessage(list.error, t)}</Alert>}
      {list.data && list.data.items.length === 0 && <EmptyState icon={<Users aria-hidden className="size-8" />} title={t('applicants.empty')} />}
      <div className="space-y-3">
        {list.data?.items.map(application => {
          const options = NEXT[application.status].filter(d => !(hiringDone && d === 'accepted'))
          return (
            <Card as="article" key={application.id} className="space-y-2" data-testid="applicant">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-bold break-words">{application.applicant_name}</p>
                  <p className="text-sm text-ink-muted">{t('applicants.applicant', { id: application.applicant_id })}</p>
                </div>
                <ApplicationStatusBadge status={application.status} />
              </div>
              <p className="text-sm text-ink-muted">{t('apply.appliedOn', { date: formatDate(application.created_at, i18n.resolvedLanguage ?? 'en') })}</p>
              {application.status === 'accepted' && <SharedPhone of="worker" phone={application.applicant_phone} />}
              {application.cover_message ? (
                <blockquote className="border-l-4 border-brand/40 pl-3 text-sm whitespace-pre-line">{application.cover_message}</blockquote>
              ) : (
                <p className="text-sm italic text-ink-muted">{t('applicants.noMessage')}</p>
              )}
              {application.employer_note && (
                <p className="text-sm">
                  <span className="font-semibold">{t('applicants.yourNote')}</span> {application.employer_note}
                </p>
              )}
              {options.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {options.map(decision => (
                    <Button
                      key={decision}
                      size="sm"
                      variant={decision === 'accepted' ? 'primary' : decision === 'rejected' ? 'ghost' : 'secondary'}
                      onClick={() => setReviewing({ application, decision })}
                    >
                      {t(`applicants.action.${decision}`)}
                    </Button>
                  ))}
                </div>
              )}
            </Card>
          )
        })}
      </div>
      {list.data && <Pager page={page} total={list.data.total} pageSize={20} busy={list.isFetching} onPage={setPage} />}
      {reviewing && <ReviewDialog jobId={id} application={reviewing.application} decision={reviewing.decision} onClose={() => setReviewing(null)} />}
    </div>
  )
}
