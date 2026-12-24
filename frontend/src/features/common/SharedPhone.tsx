import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Phone } from 'lucide-react'
import { useSession } from '../auth/SessionProvider'
import { useUpdateUser } from '../account/queries'
import { Alert } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/Field'
import { isIndianMobile } from '../../lib/phone'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { toApiError } from '../../services/api/errors'

/** The other person's number after hiring, as a tap-to-call link. */
export function SharedPhone({ of, phone }: { of: 'employer' | 'worker'; phone: string | null }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-wrap items-center gap-x-2 rounded-lg bg-brand-soft px-3 py-1 text-sm" data-testid="shared-phone">
      <Phone aria-hidden className="size-4 text-brand" />
      <span className="font-semibold">{t(`contact.${of}Phone`)}</span>
      {phone ? (
        <a href={`tel:${phone}`} className="inline-flex min-h-11 items-center text-base font-bold text-brand-strong underline">
          {phone}
        </a>
      ) : (
        <span className="py-2">{t(`contact.${of}Missing`)}</span>
      )}
    </div>
  )
}

function AddPhoneForm() {
  const { t } = useTranslation()
  const updateUser = useUpdateUser()
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)

  function save(event: FormEvent) {
    event.preventDefault()
    const phone = value.trim()
    if (!isIndianMobile(phone)) {
      setError(t('contact.invalid'))
      return
    }
    setError(null)
    updateUser.mutate(
      { phone },
      {
        onError: reason => {
          const { kind } = toApiError(reason)
          setError(kind === 'validation' ? t('contact.invalid') : kind === 'conflict' ? t('contact.taken') : apiErrorMessage(reason, t))
        },
      },
    )
  }

  return (
    <form noValidate onSubmit={save} className="mt-3 space-y-2">
      <TextField
        label={t('contact.yourPhone')}
        type="tel"
        inputMode="tel"
        autoComplete="tel"
        maxLength={20}
        value={value}
        error={error}
        onChange={e => setValue(e.target.value)}
      />
      <Button type="submit" size="sm" loading={updateUser.isPending}>
        {t('contact.save')}
      </Button>
    </form>
  )
}

/**
 * Tells the signed-in user when their number is shared, and lets them add one
 * on the spot. A number saved before the 10-digit rule can be corrected here
 * too. `hired` is only a reminder, so it hides once a usable number exists.
 */
export function MyPhoneNotice({ when }: { when: 'applying' | 'accepting' | 'hired' }) {
  const { t } = useTranslation()
  const { user } = useSession()
  if (!user) return null
  const usable = !!user.phone && isIndianMobile(user.phone)
  if (when === 'hired' && usable) return null
  return (
    <Alert tone={usable ? 'info' : 'warning'}>
      {(when !== 'hired' || !user.phone) && <p>{t(`contact.${when}`)}</p>}
      {user.phone && !usable && <p className="mt-1 font-semibold">{t('contact.incomplete', { phone: user.phone })}</p>}
      {usable ? <p className="mt-1 font-semibold">{t('contact.yourNumber', { phone: user.phone })}</p> : <AddPhoneForm />}
    </Alert>
  )
}
