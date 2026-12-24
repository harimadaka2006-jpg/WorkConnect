import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { useTranslation } from 'react-i18next'
import { LocateFixed, MapPinOff } from 'lucide-react'
import type { ProfileResponse, ProfileUpdateRequest, UserResponse, UserUpdateRequest } from '../../types/contracts'
import { useUpdateProfile, useUpdateUser } from './queries'
import { blankToNull, profileFormSchema, type ProfileFormValues } from './schemas'
import { Alert } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { SwitchField, TextAreaField, TextField } from '../../components/ui/Field'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { currentPosition, type GeoFailure } from '../../lib/geo'
import { experienceYears } from '../../lib/format'
import { displayState } from '../../lib/indianStates'
import { StateField } from '../common/StateField'
import { toApiError } from '../../services/api/errors'

function initialValues(user: UserResponse, profile: ProfileResponse): ProfileFormValues {
  return {
    full_name: user.full_name,
    phone: user.phone ?? '',
    bio: profile.bio ?? '',
    location: profile.location ?? '',
    city: profile.city ?? '',
    // Shown as the official name when recognisable ("andhrapradesh" -> "Andhra Pradesh").
    state: displayState(profile.state),
    experience_years: String(experienceYears(profile.experience_years) ?? 0),
    is_available_for_work: profile.is_available_for_work,
  }
}

/**
 * Account + profile form. Only changed fields are sent, so a save never
 * overwrites something edited elsewhere in the meantime.
 */
export function ProfileForm({
  user,
  profile,
  onSaved,
  submitLabel,
  compact = false,
}: {
  user: UserResponse
  profile: ProfileResponse
  onSaved?: () => void
  submitLabel?: string
  compact?: boolean
}) {
  const { t } = useTranslation()
  const updateUser = useUpdateUser()
  const updateProfile = useUpdateProfile()
  const [formError, setFormError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [geo, setGeo] = useState<{ busy: boolean; failure: GeoFailure | null }>({ busy: false, failure: null })
  const hasCoordinates = profile.latitude !== null && profile.longitude !== null
  const defaults = initialValues(user, profile)
  const { register, handleSubmit, formState, control, setValue, setError } = useForm<ProfileFormValues>({
    resolver: zodResolver(profileFormSchema(defaults.phone)),
    defaultValues: defaults,
  })
  const err = (name: keyof ProfileFormValues) => {
    const message = formState.errors[name]?.message
    return message ? (message.startsWith('validation.') ? t(message) : message) : undefined
  }

  async function setCoordinates(clear: boolean) {
    setGeo({ busy: true, failure: null })
    try {
      const body: ProfileUpdateRequest = clear ? { latitude: null, longitude: null } : await currentPosition()
      await updateProfile.mutateAsync(body)
      setGeo({ busy: false, failure: null })
    } catch (reason) {
      if (typeof reason === 'string') setGeo({ busy: false, failure: reason as GeoFailure })
      else {
        setGeo({ busy: false, failure: null })
        setFormError(apiErrorMessage(reason, t))
      }
    }
  }

  const onSubmit = handleSubmit(async values => {
    setFormError(null)
    setSaved(false)
    const userPatch: UserUpdateRequest = {}
    if (values.full_name.trim() !== defaults.full_name) userPatch.full_name = values.full_name.trim()
    if (values.phone.trim() !== defaults.phone) userPatch.phone = blankToNull(values.phone)
    const profilePatch: ProfileUpdateRequest = {}
    for (const key of ['bio', 'location', 'city'] as const) {
      if (values[key].trim() !== defaults[key].trim()) profilePatch[key] = blankToNull(values[key])
    }
    // Compared with the stored text, so saving also fixes an old spelling.
    if (values.state !== (profile.state ?? '').trim()) profilePatch.state = blankToNull(values.state)
    const years = values.experience_years.trim() === '' ? 0 : Number(values.experience_years)
    if (years !== Number(defaults.experience_years)) profilePatch.experience_years = years
    if (values.is_available_for_work !== defaults.is_available_for_work) profilePatch.is_available_for_work = values.is_available_for_work
    try {
      if (Object.keys(userPatch).length) await updateUser.mutateAsync(userPatch)
      if (Object.keys(profilePatch).length) await updateProfile.mutateAsync(profilePatch)
      setSaved(true)
      onSaved?.()
    } catch (error) {
      const e = toApiError(error)
      let mapped = false
      for (const issue of e.fieldIssues) {
        if (issue.field in defaults) {
          setError(issue.field as keyof ProfileFormValues, { type: 'server', message: issue.message })
          mapped = true
        }
      }
      if (!mapped) setFormError(apiErrorMessage(e, t))
    }
  })

  const available = useWatch({ control, name: 'is_available_for_work' })
  const bio = useWatch({ control, name: 'bio' })
  const stateValue = useWatch({ control, name: 'state' })
  return (
    <form noValidate onSubmit={onSubmit} className="space-y-4">
      {!compact && (
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('auth.fullName')} autoComplete="name" error={err('full_name')} {...register('full_name')} />
          <TextField label={t('auth.phone')} type="tel" inputMode="tel" autoComplete="tel" hint={t('profile.phoneHint')} error={err('phone')} {...register('phone')} />
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label={t('search.city')} autoComplete="address-level2" error={err('city')} maxLength={100} {...register('city')} />
        <StateField error={err('state')} currentValue={stateValue} {...register('state')} />
        <TextField
          containerClassName="sm:col-span-2"
          label={t('profile.area')}
          hint={t('profile.areaHint')}
          error={err('location')}
          maxLength={255}
          {...register('location')}
        />
      </div>
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line p-3">
        <p className="min-w-0 flex-1 text-sm">{hasCoordinates ? t('profile.coordsSaved') : t('profile.coordsNone')}</p>
        {hasCoordinates ? (
          <Button size="sm" variant="ghost" loading={geo.busy} onClick={() => void setCoordinates(true)}>
            <MapPinOff aria-hidden className="size-4" />
            {t('profile.coordsClear')}
          </Button>
        ) : (
          <Button size="sm" variant="secondary" loading={geo.busy} onClick={() => void setCoordinates(false)}>
            <LocateFixed aria-hidden className="size-4" />
            {t('search.useLocation')}
          </Button>
        )}
        {geo.failure && <p className="w-full text-sm text-warning">{t(`geo.${geo.failure}`)}</p>}
      </div>
      <TextField
        label={t('profile.experienceYears')}
        type="number"
        inputMode="decimal"
        min={0}
        max={80}
        step="0.5"
        error={err('experience_years')}
        {...register('experience_years')}
      />
      <TextAreaField label={t('profile.bio')} hint={t('profile.bioHint')} maxLength={2000} showCount value={bio} error={err('bio')} {...register('bio')} />
      <SwitchField
        label={t('profile.available')}
        hint={t('profile.availableHint')}
        checked={available}
        onChange={value => setValue('is_available_for_work', value, { shouldDirty: true })}
      />
      {formError && <Alert tone="danger">{formError}</Alert>}
      {saved && !formState.isSubmitting && <Alert tone="info">{t('profile.saved')}</Alert>}
      <Button type="submit" size="lg" loading={formState.isSubmitting}>
        {submitLabel ?? t('common.save')}
      </Button>
    </form>
  )
}
