import { useTranslation } from 'react-i18next'
import { Bookmark, BookmarkCheck, EyeOff } from 'lucide-react'
import { useSession } from '../auth/SessionProvider'
import { useDismiss, useSavedIds, useSavedState, useToggleSaved, type InteractionSource } from '../engagement/queries'
import { Button } from '../../components/ui/Button'
import { cn } from '../../lib/cn'

/**
 * Save / unsave. Hidden for signed-out users and on the user's own jobs.
 * `exact` (job details) asks the backend for this job's state; list cards use
 * the shared saved-id list.
 */
export function SaveButton({ jobId, employerId, compact = false, exact = false, listId }: { jobId: number; employerId: number; compact?: boolean; exact?: boolean; listId?: number | null }) {
  const { t } = useTranslation()
  const { status, user } = useSession()
  const own = user?.id === employerId
  const state = useSavedState(jobId, exact && !own)
  const ids = useSavedIds()
  const toggle = useToggleSaved(jobId, listId)
  if (status !== 'authenticated' || own) return null
  const saved = exact ? (state.data?.saved ?? false) : (ids.data?.includes(jobId) ?? false)
  const loading = exact ? state.isPending : ids.isPending
  const label = saved ? t('engagement.unsave') : t('engagement.save')
  return (
    <Button
      size={compact ? 'sm' : 'md'}
      variant="secondary"
      aria-pressed={saved}
      aria-label={compact ? label : undefined}
      title={label}
      disabled={loading || toggle.isPending}
      onClick={() => toggle.mutate(!saved)}
      className={cn(saved && 'border-brand text-brand')}
    >
      {saved ? <BookmarkCheck aria-hidden className="size-4" /> : <Bookmark aria-hidden className="size-4" />}
      {!compact && (saved ? t('engagement.saved') : t('engagement.save'))}
    </Button>
  )
}

/** "Not interested": records a dismiss signal so the job stops being recommended. */
export function DismissButton({ jobId, source, listId, onDismissed }: { jobId: number; source: InteractionSource; listId?: number | null; onDismissed: () => void }) {
  const { t } = useTranslation()
  const dismiss = useDismiss()
  return (
    <Button
      size="sm"
      variant="ghost"
      title={t('engagement.notInterested')}
      aria-label={t('engagement.notInterested')}
      loading={dismiss.isPending}
      onClick={() => dismiss.mutate({ jobId, source, listId }, { onSuccess: onDismissed })}
    >
      <EyeOff aria-hidden className="size-4" />
    </Button>
  )
}
