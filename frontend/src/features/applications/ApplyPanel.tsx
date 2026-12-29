import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Send } from 'lucide-react'
import type { JobPublicResponse } from '../../types/contracts'
import { useSession } from '../auth/SessionProvider'
import { useApply, useMyApplicationForJob, useWithdraw, WITHDRAWABLE } from './queries'
import { ApplicationStatusBadge } from './StatusBadge'
import { MyPhoneNotice, SharedPhone } from '../common/SharedPhone'
import { Alert, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { TextAreaField } from '../../components/ui/Field'
import { Modal } from '../../components/ui/Modal'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { formatDate } from '../../lib/format'

const MESSAGE_MAX = 2000

/** Apply / application status block on the job details page. */
export function ApplyPanel({ job, listId }: { job: JobPublicResponse; listId?: number }) {
  const { t, i18n } = useTranslation()
  const location = useLocation()
  const { status, user } = useSession()
  const own = user?.id === job.employer_id
  const signedIn = status === 'authenticated'
  const mine = useMyApplicationForJob(job.id, signedIn && !own)
  const apply = useApply(job.id, listId)
  const withdraw = useWithdraw()
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState('')
  const [confirmWithdraw, setConfirmWithdraw] = useState(false)
  const lang = i18n.resolvedLanguage ?? 'en'

  if (!signedIn) {
    return (
      <Alert tone="info" action={<Link to="/login" state={{ from: location.pathname }} className="font-semibold text-brand underline">{t('auth.signIn')}</Link>}>
        {t('apply.signInToApply')}
      </Alert>
    )
  }
  if (own) {
    return (
      <Alert tone="info" action={<Link to="/my-work/postings" className="font-semibold text-brand underline">{t('apply.manage')}</Link>}>
        {t('apply.ownJob')}
      </Alert>
    )
  }
  if (mine.isPending) return <Skeleton className="h-12 w-full" />

  const application = mine.data
  if (application) {
    return (
      <div className="space-y-3 rounded-xl border border-line p-3" data-testid="application-status">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{t('apply.yourApplication')}</span>
          <ApplicationStatusBadge status={application.status} />
          <span className="text-sm text-ink-muted">{t('apply.appliedOn', { date: formatDate(application.created_at, lang) })}</span>
        </div>
        {application.status === 'accepted' && (
          <>
            <SharedPhone of="employer" phone={application.employer_phone} />
            <MyPhoneNotice when="hired" />
          </>
        )}
        {application.employer_note && (
          <p className="text-sm">
            <span className="font-semibold">{t('applications.employerNote')}</span> {application.employer_note}
          </p>
        )}
        {application.status === 'withdrawn' && <p className="text-sm text-ink-muted">{t('apply.withdrawnFinal')}</p>}
        {withdraw.isError && <Alert tone="danger">{apiErrorMessage(withdraw.error, t)}</Alert>}
        {WITHDRAWABLE.has(application.status) && (
          <Button variant="secondary" onClick={() => setConfirmWithdraw(true)}>
            {t('applications.withdraw')}
          </Button>
        )}
        <ConfirmDialog
          open={confirmWithdraw}
          title={t('applications.withdrawConfirm')}
          confirmLabel={t('applications.withdraw')}
          cancelLabel={t('common.cancel')}
          busy={withdraw.isPending}
          onCancel={() => setConfirmWithdraw(false)}
          onConfirm={() => withdraw.mutate(application.id, { onSettled: () => setConfirmWithdraw(false) })}
        >
          {t('applications.withdrawHelp')}
        </ConfirmDialog>
      </div>
    )
  }

  if (job.status !== 'open') return <Alert tone="warning">{t('apply.notOpen')}</Alert>

  return (
    <>
      {mine.isError && <Alert tone="warning">{apiErrorMessage(mine.error, t)}</Alert>}
      <Button size="lg" block onClick={() => setOpen(true)}>
        <Send aria-hidden className="size-5" />
        {t('apply.applyNow')}
      </Button>
      <Modal
        open={open}
        title={t('apply.title')}
        busy={apply.isPending}
        onClose={() => setOpen(false)}
        footer={
          <>
            <Button variant="secondary" disabled={apply.isPending} onClick={() => setOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              loading={apply.isPending}
              onClick={() =>
                apply.mutate(message.trim() || null, {
                  onSuccess: () => {
                    setOpen(false)
                    setMessage('')
                  },
                })
              }
            >
              {t('apply.send')}
            </Button>
          </>
        }
      >
        <p className="font-semibold">{job.title}</p>
        <TextAreaField
          label={t('apply.messageLabel')}
          hint={t('apply.messageHint')}
          value={message}
          maxLength={MESSAGE_MAX}
          showCount
          onChange={e => setMessage(e.target.value)}
        />
        <MyPhoneNotice when="applying" />
        {apply.isError && <Alert tone="danger">{apiErrorMessage(apply.error, t)}</Alert>}
      </Modal>
    </>
  )
}
