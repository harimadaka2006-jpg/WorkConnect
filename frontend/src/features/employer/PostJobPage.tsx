import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useForm, useWatch, type UseFormReturn } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { CheckCircle2, LocateFixed, Sparkles } from 'lucide-react'
import { aiApi } from '../../services/api/endpoints'
import { toApiError } from '../../services/api/errors'
import type { JobResponse } from '../../types/contracts'
import { useCategories } from '../jobs/queries'
import { categoryLabel } from '../jobs/categoryLabel'
import { useCreateJob, useMyPosting, useUpdateJob } from './queries'
import { STEP_FIELDS, emptyJobForm, formToCreate, formToUpdate, jobFormSchema, jobToForm, type JobFormValues } from './jobForm'
import { Alert, Card, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { SelectField, TextAreaField, TextField } from '../../components/ui/Field'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { currentPosition, type GeoFailure } from '../../lib/geo'
import { formatMoney } from '../../lib/format'
import { cn } from '../../lib/cn'
import { StateField } from '../common/StateField'

type Form = UseFormReturn<JobFormValues>
const STEP_KEYS = ['describe', 'category', 'pay', 'details', 'location', 'preview'] as const

function useFieldError(form: Form) {
  const { t } = useTranslation()
  return (name: keyof JobFormValues) => {
    const message = form.formState.errors[name]?.message
    return message ? (message.startsWith('validation.') ? t(message) : message) : undefined
  }
}

function CategoryStep({ form }: { form: Form }) {
  const { t } = useTranslation()
  const categories = useCategories()
  const title = form.getValues('title').trim()
  const description = form.getValues('description').trim()
  const selected = useWatch({ control: form.control, name: 'category' })
  // Advisory only: the AI suggests, the poster decides.
  const suggestion = useQuery({
    queryKey: ['ai', 'classify', title, description],
    queryFn: ({ signal }) => aiApi.classify({ title, description }, signal),
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  })
  const suggested = suggestion.data?.suggested_marketplace_category ?? null
  const pick = (name: string) => form.setValue('category', name, { shouldDirty: true })
  return (
    <div className="space-y-4">
      <div className="rounded-xl bg-surface-sunken p-3 text-sm">
        <span className="font-semibold">{t('post.yourJob')}</span> {title}
      </div>
      {suggestion.isPending && <Skeleton className="h-20 w-full" />}
      {suggestion.isError && (
        <Alert tone="info">
          {toApiError(suggestion.error).kind === 'rate_limited' ? apiErrorMessage(suggestion.error, t) : t('post.aiUnavailable')}
        </Alert>
      )}
      {suggestion.data &&
        (suggested ? (
          <div className="space-y-2 rounded-xl border border-brand/40 bg-brand-soft p-4" data-testid="ai-suggestion">
            <p className="flex items-center gap-1 text-xs font-bold uppercase tracking-wide text-brand-strong">
              <Sparkles aria-hidden className="size-4" />
              {t('post.aiSuggestion')}
            </p>
            <p className="text-xl font-bold">{categoryLabel(t, suggested)}</p>
            <p className="text-sm">{suggestion.data.needs_confirmation ? t('post.pleaseConfirm') : t('post.checkIt')}</p>
            <Button onClick={() => pick(suggested)} variant={selected === suggested ? 'secondary' : 'primary'} disabled={selected === suggested}>
              {selected === suggested ? <CheckCircle2 aria-hidden className="size-4" /> : null}
              {selected === suggested ? t('post.using', { name: categoryLabel(t, suggested) }) : t('post.useIt', { name: categoryLabel(t, suggested) })}
            </Button>
          </div>
        ) : (
          <Alert tone="info">{t('post.noSuggestion')}</Alert>
        ))}
      <fieldset className="space-y-2">
        <legend className="font-semibold">{suggested ? t('post.orChoose') : t('post.choose')}</legend>
        <div role="group" className="grid gap-2 sm:grid-cols-2">
          {categories.data?.map(name => (
            <button
              key={name}
              type="button"
              aria-pressed={selected === name}
              onClick={() => pick(name)}
              className={cn(
                'min-h-12 rounded-xl border px-3 text-left font-semibold',
                selected === name ? 'border-brand bg-brand-soft text-brand-strong' : 'border-line hover:bg-surface-sunken',
              )}
            >
              {categoryLabel(t, name)}
            </button>
          ))}
        </div>
      </fieldset>
      <TextField label={t('post.subcategory')} hint={t('post.optional')} maxLength={150} {...form.register('subcategory')} />
    </div>
  )
}

function LocationStep({ form }: { form: Form }) {
  const { t } = useTranslation()
  const err = useFieldError(form)
  const [geo, setGeo] = useState<{ busy: boolean; failure: GeoFailure | null }>({ busy: false, failure: null })
  const stateValue = useWatch({ control: form.control, name: 'state' })
  const lat = useWatch({ control: form.control, name: 'latitude' })
  const lon = useWatch({ control: form.control, name: 'longitude' })
  async function locate() {
    setGeo({ busy: true, failure: null })
    try {
      const pos = await currentPosition()
      form.setValue('latitude', String(pos.latitude))
      form.setValue('longitude', String(pos.longitude))
      setGeo({ busy: false, failure: null })
    } catch (reason) {
      setGeo({ busy: false, failure: reason as GeoFailure })
    }
  }
  return (
    <div className="space-y-4">
      <TextField label={t('post.location')} hint={t('post.locationHint')} maxLength={255} error={err('location')} {...form.register('location')} />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label={t('search.city')} maxLength={100} error={err('city')} {...form.register('city')} />
        <StateField error={err('state')} currentValue={stateValue} {...form.register('state')} />
      </div>
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line p-3">
        <p className="min-w-0 flex-1 text-sm">{lat && lon ? t('post.coordsSet') : t('post.coordsHint')}</p>
        {lat && lon ? (
          <Button size="sm" variant="ghost" onClick={() => { form.setValue('latitude', ''); form.setValue('longitude', '') }}>
            {t('profile.coordsClear')}
          </Button>
        ) : (
          <Button size="sm" variant="secondary" loading={geo.busy} onClick={() => void locate()}>
            <LocateFixed aria-hidden className="size-4" />
            {t('post.useHere')}
          </Button>
        )}
        {geo.failure && <p className="w-full text-sm text-warning">{t(`geo.${geo.failure}`)}</p>}
      </div>
      <TextField label={t('post.closes')} hint={t('post.closesHint')} type="date" error={err('expires_on')} {...form.register('expires_on')} />
    </div>
  )
}

function Preview({ values }: { values: JobFormValues }) {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? 'en'
  const rows: Array<[string, string]> = [
    [t('search.category'), values.category ? categoryLabel(t, values.category) + (values.subcategory ? ` · ${values.subcategory}` : '') : t('post.noCategory')],
    [t('post.pay'), `${formatMoney(values.wage_amount, 'INR', lang)} ${t(`job.per${values.wage_type[0].toUpperCase()}${values.wage_type.slice(1)}`)}`],
    [t('post.workers'), values.workers_required],
    [t('post.experience'), Number(values.experience_required) > 0 ? t('job.experience', { years: Number(values.experience_required) }) : t('job.noExperience')],
    [t('job.skills'), values.required_skills || '—'],
    [t('job.language'), { en: 'English', te: 'తెలుగు', hi: 'हिन्दी' }[values.language]],
    [t('job.location'), [values.location, values.city, values.state].filter(Boolean).join(', ')],
    [t('post.closes'), values.expires_on || t('post.noClosing')],
  ]
  return (
    <div className="space-y-3">
      <h2 className="text-xl font-bold">{values.title}</h2>
      <p className="whitespace-pre-line text-sm">{values.description}</p>
      <dl className="divide-y divide-line rounded-xl border border-line">
        {rows.map(([k, v]) => (
          <div key={k} className="flex gap-3 px-3 py-2 text-sm">
            <dt className="w-32 shrink-0 text-ink-muted">{k}</dt>
            <dd className="min-w-0 font-medium">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function JobWizard({ initial, existing, original }: { initial: JobFormValues; existing?: JobResponse; original?: JobFormValues }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [formError, setFormError] = useState<string | null>(null)
  const form = useForm<JobFormValues>({ resolver: zodResolver(jobFormSchema), defaultValues: initial, mode: 'onTouched' })
  const err = useFieldError(form)
  const create = useCreateJob()
  const update = useUpdateJob(existing?.id ?? 0)
  const last = STEP_KEYS.length - 1

  async function next() {
    const ok = await form.trigger(STEP_FIELDS[step])
    if (ok) setStep(s => Math.min(last, s + 1))
  }

  const submit = form.handleSubmit(async values => {
    setFormError(null)
    try {
      if (existing) {
        const patch = formToUpdate(values, original ?? initial)
        if (Object.keys(patch).length) await update.mutateAsync(patch)
        navigate('/my-work/postings', { replace: true, state: { notice: Object.keys(patch).length ? 'updated' : 'unchanged' } })
      } else {
        await create.mutateAsync(formToCreate(values))
        navigate('/my-work/postings', { replace: true, state: { notice: 'created' } })
      }
    } catch (error) {
      const e = toApiError(error)
      for (const issue of e.fieldIssues) {
        if (issue.field in initial) form.setError(issue.field as keyof JobFormValues, { type: 'server', message: issue.message })
      }
      setFormError(apiErrorMessage(e, t))
    }
  })

  const description = useWatch({ control: form.control, name: 'description' })
  return (
    <form
      noValidate
      onSubmit={event => {
        if (step === last) {
          void submit(event)
          return
        }
        event.preventDefault()
        void next()
      }}
      className="space-y-4"
    >
      <p className="text-sm font-semibold text-brand">
        {t('post.stepOf', { step: step + 1, total: STEP_KEYS.length })} · {t(`post.steps.${STEP_KEYS[step]}`)}
      </p>
      {existing && <Alert tone="warning">{existing.status === 'open' ? t('post.editOpenWarning') : t('post.editWarning')}</Alert>}
      <Card className="space-y-4">
        {step === 0 && (
          <>
            <h1 className="text-xl font-bold">{t('post.describeTitle')}</h1>
            <TextField label={t('post.title')} hint={t('post.titleHint')} maxLength={255} error={err('title')} {...form.register('title')} />
            <TextAreaField
              label={t('post.description')}
              hint={t('post.descriptionHint')}
              maxLength={5000}
              showCount
              rows={6}
              value={description}
              error={err('description')}
              {...form.register('description')}
            />
          </>
        )}
        {step === 1 && <CategoryStep form={form} />}
        {step === 2 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label={t('post.wageAmount')} type="number" inputMode="decimal" min={0} step="0.01" error={err('wage_amount')} {...form.register('wage_amount')} />
            <SelectField label={t('search.wageType')} error={err('wage_type')} {...form.register('wage_type')}>
              <option value="hourly">{t('job.perHourly')}</option>
              <option value="daily">{t('job.perDaily')}</option>
              <option value="monthly">{t('job.perMonthly')}</option>
            </SelectField>
            <TextField label={t('post.workers')} type="number" inputMode="numeric" min={1} max={10000} step="1" error={err('workers_required')} {...form.register('workers_required')} />
          </div>
        )}
        {step === 3 && (
          <div className="space-y-4">
            <TextField label={t('post.experience')} hint={t('post.experienceHint')} type="number" inputMode="decimal" min={0} max={80} step="0.5" error={err('experience_required')} {...form.register('experience_required')} />
            <TextAreaField label={t('job.skills')} hint={t('post.skillsHint')} maxLength={2000} rows={3} error={err('required_skills')} {...form.register('required_skills')} />
            <SelectField label={t('job.language')} hint={t('post.languageHint')} {...form.register('language')}>
              <option value="en">English</option>
              <option value="te">తెలుగు</option>
              <option value="hi">हिन्दी</option>
            </SelectField>
          </div>
        )}
        {step === 4 && <LocationStep form={form} />}
        {step === 5 && (
          <>
            <Preview values={form.getValues()} />
            <Alert tone="info">{t('post.whatNext')}</Alert>
          </>
        )}
      </Card>
      {formError && <Alert tone="danger">{formError}</Alert>}
      <div className="flex flex-wrap justify-between gap-2">
        {step > 0 ? (
          <Button variant="secondary" onClick={() => setStep(s => s - 1)} disabled={form.formState.isSubmitting}>
            {step === last ? t('post.edit') : t('onboarding.back')}
          </Button>
        ) : (
          <Link to="/my-work/postings" className="inline-flex min-h-11 items-center px-3 font-semibold text-brand underline">
            {t('common.cancel')}
          </Link>
        )}
        <Button type="submit" size="lg" loading={form.formState.isSubmitting}>
          {step === last ? (existing ? t('post.saveChanges') : t('post.submit')) : t('onboarding.continue')}
        </Button>
      </div>
    </form>
  )
}

export function PostJobPage() {
  const { t, i18n } = useTranslation()
  const lang = (['en', 'te', 'hi'].includes(i18n.resolvedLanguage ?? '') ? i18n.resolvedLanguage : 'en') as 'en' | 'te' | 'hi'
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <PageHeader title={t('nav.postJob')} />
      <JobWizard initial={emptyJobForm(lang)} />
    </div>
  )
}

export function EditJobPage() {
  const { t } = useTranslation()
  const { jobId } = useParams()
  const id = Number(jobId)
  const job = useMyPosting(id)
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <PageHeader title={t('post.editTitle')} />
      {job.isPending && <Skeleton className="h-96 w-full" />}
      {job.isError && <Alert tone="danger">{apiErrorMessage(job.error, t)}</Alert>}
      {job.data &&
        (job.data.status === 'draft' || job.data.status === 'open' ? (
          <JobWizard key={job.data.updated_at} initial={jobToForm(job.data)} original={jobToForm(job.data, { raw: true })} existing={job.data} />
        ) : (
          <Alert tone="warning">{t('post.notEditable')}</Alert>
        ))}
    </div>
  )
}
