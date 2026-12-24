import { useCallback, useRef, useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Camera, Trash2 } from 'lucide-react'
import { usePhoto, useSavePhoto } from './queries'
import { Alert } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { cn } from '../../lib/cn'
import { squarePhoto } from '../../lib/photo'

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map(part => part[0]?.toUpperCase())
    .join('')
}

/** The signed-in user's photo, or their initials until one is loaded. */
export function ProfileAvatar({ name, url, className }: { name: string; url: string | null; className?: string }) {
  const photo = usePhoto(url).data
  const showPhoto = useCallback(
    (image: HTMLImageElement | null) => {
      if (!image || !photo) return
      const objectUrl = URL.createObjectURL(photo)
      image.src = objectUrl
      return () => URL.revokeObjectURL(objectUrl)
    },
    [photo],
  )
  return (
    <span aria-hidden className={cn('flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-brand font-bold text-on-brand', className)}>
      {photo ? <img ref={showPhoto} alt="" className="size-full object-cover" data-testid="profile-photo" /> : initials(name)}
    </span>
  )
}

export function PhotoEditor({ name, url }: { name: string; url: string | null }) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const save = useSavePhoto()
  const [preparing, setPreparing] = useState(false)
  const [unreadable, setUnreadable] = useState(false)
  const busy = preparing || save.isPending

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // so the same file can be chosen again
    if (!file) return
    save.reset()
    setUnreadable(false)
    setPreparing(true)
    try {
      save.mutate(await squarePhoto(file))
    } catch {
      setUnreadable(true)
    } finally {
      setPreparing(false)
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-4">
        <ProfileAvatar name={name} url={url} className="size-20 text-2xl" />
        <div className="min-w-0 space-y-2">
          <h2 className="font-bold">{t('profile.photo')}</h2>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" loading={busy} onClick={() => input.current?.click()}>
              {!busy && <Camera aria-hidden className="size-4" />}
              {url ? t('profile.photoChange') : t('profile.photoAdd')}
            </Button>
            {url && (
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  setUnreadable(false)
                  save.mutate(null)
                }}
              >
                <Trash2 aria-hidden className="size-4" />
                {t('profile.photoRemove')}
              </Button>
            )}
          </div>
          <p className="text-sm text-ink-muted">{t('profile.photoPrivate')}</p>
        </div>
      </div>
      <input ref={input} type="file" accept="image/*" hidden aria-label={t('profile.photo')} onChange={event => void choose(event)} />
      {unreadable && <Alert tone="danger">{t('profile.photoUnreadable')}</Alert>}
      {save.isError && <Alert tone="danger">{apiErrorMessage(save.error, t)}</Alert>}
    </div>
  )
}
