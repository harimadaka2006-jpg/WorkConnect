import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useMutation } from '@tanstack/react-query'
import { Mic, Search, Square, X } from 'lucide-react'
import { aiApi, type Language } from '../../services/api/endpoints'
import { toApiError } from '../../services/api/errors'
import { useRecorder, MAX_SECONDS } from './recorder'
import { JobCard, JobGrid } from '../jobs/JobCard'
import { isCatalogTooLarge } from '../jobs/aiErrors'
import { Alert, EmptyState, PageHeader, Spinner } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { ChipTabs } from '../../components/ui/Tabs'
import { TextField } from '../../components/ui/Field'
import { apiErrorMessage } from '../../lib/apiErrorMessage'

const LANGS: Array<{ id: Language; label: string }> = [
  { id: 'en', label: 'English' },
  { id: 'te', label: 'తెలుగు' },
  { id: 'hi', label: 'हिन्दी' },
]

function clock(seconds: number) {
  return `0:${String(Math.min(seconds, 59)).padStart(2, '0')}`
}

export function VoiceSearchPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const initial = (['en', 'te', 'hi'].includes(i18n.resolvedLanguage ?? '') ? i18n.resolvedLanguage : 'en') as Language
  const [language, setLanguage] = useState<Language>(initial)
  const [transcript, setTranscript] = useState('')
  const [dismissed, setDismissed] = useState<Set<number>>(() => new Set())
  const upload = useMutation({
    mutationFn: (audio: Blob) => aiApi.voiceSearch(audio, language),
    onSuccess: data => setTranscript(data.transcript),
  })
  const recorder = useRecorder(audio => upload.mutate(audio))
  const recording = recorder.state === 'recording'
  const busy = recorder.state !== 'idle' || upload.isPending

  function voiceError(error: unknown): string {
    const e = toApiError(error)
    if (isCatalogTooLarge(error)) return t('home.catalogTooLarge')
    if (e.kind === 'validation') return t('voice.notUnderstood')
    if (e.kind === 'too_large') return t('voice.tooLong')
    if (e.kind === 'unavailable') return t('voice.serviceDown')
    return apiErrorMessage(error, t)
  }

  const result = upload.data
  const items = result?.items.filter(item => !dismissed.has(item.job.id)) ?? []

  return (
    <div className="space-y-5">
      <PageHeader title={t('voice.title')} />
      <section className="space-y-4 rounded-2xl border border-line bg-surface-raised p-4 text-center sm:p-6">
        <ChipTabs label={t('voice.language')} value={language} options={LANGS} onChange={value => !busy && setLanguage(value)} />
        <div className="flex flex-col items-center gap-3 py-4">
          <span
            aria-hidden
            className={`flex size-24 items-center justify-center rounded-full ${recording ? 'animate-pulse bg-danger text-white' : 'bg-brand text-on-brand'}`}
          >
            <Mic className="size-10" />
          </span>
          <p className="text-lg font-semibold" aria-live="polite">
            {recording
              ? t('voice.listening')
              : recorder.state === 'requesting'
                ? t('voice.allowMic')
                : upload.isPending
                  ? t('voice.processing')
                  : t('voice.tapToSpeak')}
          </p>
          {recording && (
            <p className="font-mono text-sm text-ink-muted" data-testid="voice-timer">
              {clock(recorder.elapsed)} / {clock(MAX_SECONDS)}
            </p>
          )}
          <div className="flex flex-wrap justify-center gap-2">
            {recording ? (
              <>
                <Button variant="secondary" size="lg" onClick={recorder.cancel}>
                  <X aria-hidden className="size-5" />
                  {t('common.cancel')}
                </Button>
                <Button variant="danger" size="lg" onClick={recorder.stop}>
                  <Square aria-hidden className="size-5" />
                  {t('voice.stop')}
                </Button>
              </>
            ) : (
              <Button size="lg" onClick={() => void recorder.start()} disabled={busy} loading={upload.isPending}>
                <Mic aria-hidden className="size-5" />
                {result ? t('voice.again') : t('voice.start')}
              </Button>
            )}
          </div>
          <p className="max-w-md text-sm text-ink-muted">{t('voice.limits', { seconds: MAX_SECONDS })}</p>
        </div>
        {recorder.failure && <Alert tone="warning">{t(`voice.failure.${recorder.failure}`)}</Alert>}
        {upload.isError && <Alert tone="warning">{voiceError(upload.error)}</Alert>}
      </section>

      {upload.isPending && <Spinner label={t('voice.processing')} />}

      {result && (
        <section className="space-y-4">
          <form
            role="search"
            className="space-y-2 rounded-2xl border border-line bg-surface-raised p-4"
            onSubmit={event => {
              event.preventDefault()
              const q = transcript.trim()
              if (q) navigate(`/search?mode=ai&q=${encodeURIComponent(q.slice(0, 500))}`)
            }}
          >
            <TextField
              label={t('voice.weHeard')}
              hint={t('voice.correctHint')}
              value={transcript}
              maxLength={500}
              lang={result.language}
              onChange={e => setTranscript(e.target.value)}
            />
            <Button type="submit" disabled={!transcript.trim()}>
              <Search aria-hidden className="size-4" />
              {t('voice.searchCorrected')}
            </Button>
          </form>
          {!result.transcript.trim() ? (
            <EmptyState title={t('voice.nothingHeard')} />
          ) : items.length ? (
            <>
              <p className="text-sm text-ink-muted" aria-live="polite">
                {t('search.aiResultsCount', { count: items.length })}
              </p>
              {result.unindexed_candidates > 0 && <Alert tone="info">{t('home.notIndexed')}</Alert>}
              <JobGrid>
                {items.map(item => (
                  <JobCard
                    key={item.job.id}
                    job={item.job}
                    distanceKm={item.distance_km}
                    source="voice_search"
                    listId={result.shown_list_id}
                    onDismiss={() => setDismissed(prev => new Set(prev).add(item.job.id))}
                  />
                ))}
              </JobGrid>
            </>
          ) : (
            <EmptyState title={t('search.aiNoResults')} />
          )}
        </section>
      )}
    </div>
  )
}
