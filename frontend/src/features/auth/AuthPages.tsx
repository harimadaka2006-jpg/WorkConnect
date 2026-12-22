import { useState } from 'react'
import { useForm, type FieldError } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Eye, EyeOff } from 'lucide-react'
import { useSession } from './SessionProvider'
import { loginSchema, registerSchema, PASSWORD_MAX, PASSWORD_MIN, type LoginValues, type RegisterValues } from './schemas'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/Field'
import { Alert, Card } from '../../components/ui/Feedback'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { toApiError } from '../../services/api/errors'

function useFieldError() {
  const { t } = useTranslation()
  return (error?: FieldError) => {
    const message = error?.message
    if (!message) return undefined
    // Our zod messages are i18n keys; server messages are shown as sent.
    if (!message.startsWith('validation.')) return message
    return t(message, { count: message === 'validation.passwordMin' ? PASSWORD_MIN : PASSWORD_MAX })
  }
}

function PasswordToggle({ shown, onToggle }: { shown: boolean; onToggle: () => void }) {
  const { t } = useTranslation()
  return (
    <button
      type="button"
      onClick={onToggle}
      className="inline-flex size-10 items-center justify-center rounded-lg text-ink-muted hover:bg-surface-sunken"
      aria-label={shown ? t('auth.hidePassword') : t('auth.showPassword')}
      aria-pressed={shown}
    >
      {shown ? <EyeOff aria-hidden className="size-5" /> : <Eye aria-hidden className="size-5" />}
    </button>
  )
}

function useAfterAuth(onboarding = false) {
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from
  const target = from && from.startsWith('/') && !from.startsWith('//') ? from : '/'
  // New accounts go through the short setup first, then on to where they were heading.
  return () => (onboarding ? navigate('/welcome', { replace: true, state: { from: target } }) : navigate(target, { replace: true }))
}

export function LoginPage() {
  const { t } = useTranslation()
  const { login, endedReason } = useSession()
  const location = useLocation()
  const done = useAfterAuth()
  const fieldError = useFieldError()
  const [formError, setFormError] = useState<string | null>(null)
  const [showPassword, setShowPassword] = useState(false)
  const { register, handleSubmit, formState } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  const onSubmit = handleSubmit(async values => {
    setFormError(null)
    try {
      await login({ email: values.email, password: values.password })
      done()
    } catch (error) {
      const e = toApiError(error)
      setFormError(e.kind === 'unauthorized' ? t('errors.badCredentials') : apiErrorMessage(e, t))
    }
  })

  return (
    <div className="mx-auto w-full max-w-md">
      <Card className="space-y-5">
        <div>
          <h1 className="text-2xl font-bold">{t('auth.signInTitle')}</h1>
          <p className="mt-1 text-ink-muted">{t('auth.signInSubtitle')}</p>
        </div>
        {endedReason === 'expired' && <Alert tone="warning">{t('auth.sessionExpired')}</Alert>}
        {formError && <Alert tone="danger">{formError}</Alert>}
        <form noValidate onSubmit={onSubmit} className="space-y-4">
          <TextField
            label={t('auth.email')}
            type="email"
            autoComplete="email"
            inputMode="email"
            error={fieldError(formState.errors.email)}
            {...register('email')}
          />
          <TextField
            label={t('auth.password')}
            type={showPassword ? 'text' : 'password'}
            autoComplete="current-password"
            error={fieldError(formState.errors.password)}
            trailing={<PasswordToggle shown={showPassword} onToggle={() => setShowPassword(s => !s)} />}
            {...register('password')}
          />
          <Button type="submit" size="lg" block loading={formState.isSubmitting}>
            {formState.isSubmitting ? t('auth.working') : t('auth.signIn')}
          </Button>
        </form>
        <p className="text-sm text-ink-muted">
          {t('auth.needAccount')}{' '}
          <Link to="/register" state={location.state} className="font-semibold text-brand underline">
            {t('auth.register')}
          </Link>
        </p>
        <p className="text-sm">
          <Link to="/search?mode=browse" className="text-brand underline">
            {t('auth.browseWithoutAccount')}
          </Link>
        </p>
      </Card>
    </div>
  )
}

export function RegisterPage() {
  const { t } = useTranslation()
  const { register: createAccount } = useSession()
  const done = useAfterAuth(true)
  const fieldError = useFieldError()
  const location = useLocation()
  const [formError, setFormError] = useState<string | null>(null)
  const [showPassword, setShowPassword] = useState(false)
  const { register, handleSubmit, formState, setError } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: '', email: '', phone: '', password: '' },
  })

  const onSubmit = handleSubmit(async values => {
    setFormError(null)
    try {
      await createAccount({
        full_name: values.full_name,
        email: values.email,
        phone: values.phone || null,
        password: values.password,
      })
      done()
    } catch (error) {
      const e = toApiError(error)
      // Map backend field validation onto the matching inputs.
      let mapped = false
      for (const issue of e.fieldIssues) {
        const field = issue.field as keyof RegisterValues
        if (['full_name', 'email', 'phone', 'password'].includes(field)) {
          setError(field, { type: 'server', message: issue.message })
          mapped = true
        }
      }
      if (!mapped) setFormError(apiErrorMessage(e, t))
    }
  })

  return (
    <div className="mx-auto w-full max-w-md">
      <Card className="space-y-5">
        <div>
          <h1 className="text-2xl font-bold">{t('auth.registerTitle')}</h1>
          <p className="mt-1 text-ink-muted">{t('auth.registerSubtitle')}</p>
        </div>
        {formError && <Alert tone="danger">{formError}</Alert>}
        <form noValidate onSubmit={onSubmit} className="space-y-4">
          <TextField label={t('auth.fullName')} autoComplete="name" error={fieldError(formState.errors.full_name)} {...register('full_name')} />
          <TextField
            label={t('auth.email')}
            type="email"
            autoComplete="email"
            inputMode="email"
            error={fieldError(formState.errors.email)}
            {...register('email')}
          />
          <TextField label={t('auth.phone')} type="tel" autoComplete="tel" inputMode="tel" hint={t('profile.phoneHint')} error={fieldError(formState.errors.phone)} {...register('phone')} />
          <TextField
            label={t('auth.password')}
            type={showPassword ? 'text' : 'password'}
            autoComplete="new-password"
            hint={t('auth.passwordHint')}
            error={fieldError(formState.errors.password)}
            trailing={<PasswordToggle shown={showPassword} onToggle={() => setShowPassword(s => !s)} />}
            {...register('password')}
          />
          <Button type="submit" size="lg" block loading={formState.isSubmitting}>
            {formState.isSubmitting ? t('auth.working') : t('auth.register')}
          </Button>
        </form>
        <p className="text-sm text-ink-muted">
          {t('auth.haveAccount')}{' '}
          <Link to="/login" state={location.state} className="font-semibold text-brand underline">
            {t('auth.signIn')}
          </Link>
        </p>
      </Card>
    </div>
  )
}
