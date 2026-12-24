import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Activity, KeyRound, RefreshCw, ShieldAlert, Tags } from 'lucide-react'
import type { ModerationStatus } from '../../services/api/endpoints'
import type { JobResponse, Screening } from '../../types/contracts'
import { useAdminJob, useAdminJobs, useAiHealth, useModeration } from './queries'
import { RULE_SCORE_MAX, storedScreening } from './risk'
import { SkillsAdmin } from './SkillsAdmin'
import { PasswordResets } from './PasswordResets'
import { JobStatusBadge, ModerationBadge } from '../employer/badges'
import { JobWage } from '../jobs/JobCard'
import { jobPlace } from '../jobs/jobPlace'
import { categoryLabel } from '../jobs/categoryLabel'
import { Alert, Badge, Card, EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { TextAreaField } from '../../components/ui/Field'
import { ChipTabs, Pager } from '../../components/ui/Tabs'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { formatDate } from '../../lib/format'
import { cn } from '../../lib/cn'

const FILTERS: Array<ModerationStatus | ''> = ['pending', 'flagged', 'approved', 'rejected', '']
type Decision = 'approved' | 'flagged' | 'rejected'

function RiskPanel({ screening, explanation }: { screening: Screening; explanation?: string }) {
  const { t } = useTranslation()
  const tone = screening.review_priority === 'high_review' ? 'danger' : screening.review_priority === 'review' ? 'warning' : 'info'
  return (
    <Alert tone={tone}>
      <p className="font-semibold" data-testid="rule-score">
        {t(`admin.priority.${screening.review_priority}`)} · {t('admin.ruleScore', { score: screening.rule_score, max: RULE_SCORE_MAX })}
      </p>
      <p className="text-xs">{t('admin.scoreNote', { max: RULE_SCORE_MAX })}</p>
      {screening.flags.length > 0 && (
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {screening.flags.map((flag, i) => (
            <li key={`${flag.code}-${i}`}>
              {t(`admin.flags.${flag.code}`, { defaultValue: flag.code })} (+{flag.weight}){flag.evidence ? `: “${flag.evidence}”` : ''}
            </li>
          ))}
        </ul>
      )}
      {explanation && <p className="mt-2 text-xs">{explanation}</p>}
    </Alert>
  )
}

function JobReview({ jobId, onDone }: { jobId: number; onDone: () => void }) {
  const { t, i18n } = useTranslation()
  const job = useAdminJob(jobId)
  const { moderate, screen } = useModeration()
  const [reason, setReason] = useState('')
  const [fresh, setFresh] = useState<{ screening: Screening; explanation?: string } | null>(null)
  if (job.isPending) return <Skeleton className="h-80 w-full" />
  if (job.isError) return <Alert tone="danger">{apiErrorMessage(job.error, t)}</Alert>
  const j: JobResponse = job.data
  const screening = fresh?.screening ?? storedScreening(j)
  const screenable = j.status === 'draft' && j.moderation_status === 'pending'
  const terminal = j.status === 'closed' || j.status === 'cancelled' || j.status === 'filled'
  function decide(decision: Decision) {
    moderate.mutate(
      { jobId: j.id, body: { moderation_status: decision, reason: reason.trim() || null, expected_content_hash: j.content_hash ?? null } },
      { onSuccess: () => { setReason(''); onDone() } },
    )
  }
  return (
    <Card className="space-y-3" data-testid="admin-review">
      <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
        {t('admin.jobNumber', { id: j.id })}
        {j.category ? ` · ${categoryLabel(t, j.category)}` : ''}
      </p>
      <h2 className="text-xl font-bold">{j.title}</h2>
      <div className="flex flex-wrap gap-1">
        <JobStatusBadge status={j.status} />
        <ModerationBadge status={j.moderation_status} />
      </div>
      <p className="whitespace-pre-line text-sm">{j.description}</p>
      <div className="flex flex-wrap items-center gap-x-3 text-sm text-ink-muted">
        <JobWage job={j} />
        <span>{jobPlace(j)}</span>
        <span>{t('job.workersRequired', { count: j.workers_required })}</span>
        <span>{t('admin.postedBy', { id: j.employer_id })}</span>
        <span>{formatDate(j.created_at, i18n.resolvedLanguage ?? 'en')}</span>
      </div>
      {j.required_skills && <p className="text-sm"><span className="font-semibold">{t('job.skills')}:</span> {j.required_skills}</p>}
      {screening ? <RiskPanel screening={screening} explanation={fresh?.explanation} /> : <p className="text-sm text-ink-muted">{t('admin.notScreened')}</p>}
      {screenable && (
        <Button
          variant="secondary"
          size="sm"
          loading={screen.isPending}
          onClick={() => screen.mutate(j.id, { onSuccess: r => setFresh({ screening: r.screening, explanation: r.score_explanation }) })}
        >
          <RefreshCw aria-hidden className="size-4" />
          {screening ? t('admin.screenAgain') : t('admin.screen')}
        </Button>
      )}
      {screen.isError && <Alert tone="warning">{apiErrorMessage(screen.error, t)}</Alert>}
      {j.moderation_reason && <p className="text-sm"><span className="font-semibold">{t('postings.reason')}</span> {j.moderation_reason}</p>}
      {terminal ? (
        <Alert tone="info">{t('admin.terminal')}</Alert>
      ) : (
        <>
          <TextAreaField label={t('admin.reason')} hint={t('admin.reasonHint')} maxLength={2000} value={reason} onChange={e => setReason(e.target.value)} rows={3} />
          {moderate.isError && <Alert tone="danger">{apiErrorMessage(moderate.error, t)}</Alert>}
          <div className="flex flex-wrap gap-2">
            <Button variant="danger" loading={moderate.isPending && moderate.variables?.body.moderation_status === 'rejected'} disabled={moderate.isPending || j.moderation_status === 'rejected'} onClick={() => decide('rejected')}>
              {t('admin.reject')}
            </Button>
            <Button variant="secondary" loading={moderate.isPending && moderate.variables?.body.moderation_status === 'flagged'} disabled={moderate.isPending || j.moderation_status === 'flagged'} onClick={() => decide('flagged')}>
              {t('admin.flag')}
            </Button>
            <Button loading={moderate.isPending && moderate.variables?.body.moderation_status === 'approved'} disabled={moderate.isPending || j.moderation_status === 'approved'} onClick={() => decide('approved')}>
              {t('admin.approve')}
            </Button>
          </div>
          <p className="text-xs text-ink-muted">{t('admin.approveNote')}</p>
        </>
      )}
    </Card>
  )
}

function Moderation() {
  const { t, i18n } = useTranslation()
  const [filter, setFilter] = useState<ModerationStatus | ''>('pending')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<number | null>(null)
  const list = useAdminJobs(filter, page)
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_24rem]">
      <div className="space-y-3">
        <ChipTabs
          label={t('admin.filter')}
          value={filter}
          onChange={value => {
            setFilter(value)
            setPage(1)
            setSelected(null)
          }}
          options={FILTERS.map(id => ({ id, label: id ? t(`postings.moderation.${id}`) : t('myWork.all') }))}
        />
        {list.isPending && <Skeleton className="h-60 w-full" />}
        {list.isError && <Alert tone="danger">{apiErrorMessage(list.error, t)}</Alert>}
        {list.data && list.data.items.length === 0 && <EmptyState title={t('admin.queueEmpty')} />}
        {list.data && list.data.items.length > 0 && (
          <div className="overflow-x-auto rounded-2xl border border-line bg-surface-raised">
            <table className="w-full min-w-[32rem] text-sm">
              <thead className="bg-surface-sunken text-left text-xs uppercase tracking-wide text-ink-muted">
                <tr>
                  <th scope="col" className="px-3 py-2">{t('admin.id')}</th>
                  <th scope="col" className="px-3 py-2">{t('admin.job')}</th>
                  <th scope="col" className="px-3 py-2">{t('admin.created')}</th>
                  <th scope="col" className="px-3 py-2">{t('admin.status')}</th>
                  <th scope="col" className="px-3 py-2">{t('admin.risk')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {list.data.items.map(job => {
                  const s = storedScreening(job)
                  return (
                    <tr key={job.id} className={cn('cursor-pointer hover:bg-surface-sunken', selected === job.id && 'bg-brand-soft')} onClick={() => setSelected(job.id)}>
                      <td className="px-3 py-2 font-mono">#{job.id}</td>
                      <td className="px-3 py-2">
                        <button type="button" className="text-left font-semibold hover:underline" onClick={() => setSelected(job.id)} aria-pressed={selected === job.id}>
                          {job.title}
                        </button>
                        <span className="block text-xs text-ink-muted">{t('admin.postedBy', { id: job.employer_id })}</span>
                      </td>
                      <td className="px-3 py-2">{formatDate(job.created_at, i18n.resolvedLanguage ?? 'en')}</td>
                      <td className="px-3 py-2"><ModerationBadge status={job.moderation_status} /></td>
                      <td className="px-3 py-2">
                        {s ? <Badge tone={s.review_priority === 'high_review' ? 'danger' : s.review_priority === 'review' ? 'warning' : 'neutral'}>{s.rule_score} / {RULE_SCORE_MAX}</Badge> : <span className="text-ink-muted">{t('admin.notScreenedShort')}</span>}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        {list.data && <Pager page={page} total={list.data.total} pageSize={20} busy={list.isFetching} onPage={setPage} />}
      </div>
      <div>{selected ? <JobReview key={selected} jobId={selected} onDone={() => undefined} /> : <EmptyState icon={<ShieldAlert aria-hidden className="size-8" />} title={t('admin.pickJob')} />}</div>
    </div>
  )
}

function AiHealth() {
  const { t } = useTranslation()
  const health = useAiHealth()
  if (health.isPending) return <Skeleton className="h-40 w-full" />
  if (health.isError)
    return (
      <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void health.refetch()}>{t('auth.retry')}</Button>}>
        {t('admin.aiDown')} {apiErrorMessage(health.error, t)}
      </Alert>
    )
  const h = health.data
  const rows: Array<[string, string]> = [
    [t('admin.health.status'), h.status],
    [t('admin.health.model'), `${h.model_name} (${h.model_version})`],
    [t('admin.health.dimension'), String(h.dimension)],
    [t('admin.health.device'), h.device],
    [t('admin.health.reranker'), h.reranker_device],
    [t('admin.health.whisper'), h.whisper_loaded ? t('admin.health.loaded') : t('admin.health.notLoaded')],
  ]
  if (h.cuda_allocated_mib != null) rows.push([t('admin.health.cudaAllocated'), `${h.cuda_allocated_mib.toFixed(0)} MiB`])
  if (h.cuda_reserved_mib != null) rows.push([t('admin.health.cudaReserved'), `${h.cuda_reserved_mib.toFixed(0)} MiB`])
  if (h.cuda_peak_allocated_mib != null) rows.push([t('admin.health.cudaPeak'), `${h.cuda_peak_allocated_mib.toFixed(0)} MiB`])
  return (
    <Card className="max-w-xl space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-bold">{t('admin.aiHealth')}</h2>
        <Button size="sm" variant="secondary" loading={health.isFetching} onClick={() => void health.refetch()}>
          <RefreshCw aria-hidden className="size-4" />
          {t('home.refresh')}
        </Button>
      </div>
      <dl className="divide-y divide-line rounded-xl border border-line" data-testid="ai-health">
        {rows.map(([k, v]) => (
          <div key={k} className="flex gap-3 px-3 py-2 text-sm">
            <dt className="w-40 shrink-0 text-ink-muted">{k}</dt>
            <dd className="min-w-0 break-words font-medium">{v}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

export function AdminPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<'moderation' | 'resets' | 'skills' | 'health'>('moderation')
  return (
    <div className="space-y-4">
      <PageHeader title={t('nav.admin')} />
      <ChipTabs
        label={t('nav.admin')}
        value={tab}
        onChange={setTab}
        options={[
          { id: 'moderation', label: <span className="inline-flex items-center gap-1"><ShieldAlert aria-hidden className="size-4" />{t('admin.moderation')}</span> },
          { id: 'resets', label: <span className="inline-flex items-center gap-1"><KeyRound aria-hidden className="size-4" />{t('admin.resets')}</span> },
          { id: 'skills', label: <span className="inline-flex items-center gap-1"><Tags aria-hidden className="size-4" />{t('admin.skills')}</span> },
          { id: 'health', label: <span className="inline-flex items-center gap-1"><Activity aria-hidden className="size-4" />{t('admin.aiHealth')}</span> },
        ]}
      />
      {tab === 'moderation' && <Moderation />}
      {tab === 'resets' && <PasswordResets />}
      {tab === 'skills' && <SkillsAdmin />}
      {tab === 'health' && <AiHealth />}
    </div>
  )
}
