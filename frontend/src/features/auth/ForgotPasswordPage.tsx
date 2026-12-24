import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { PasswordToggle } from './AuthPages'
import { useFieldError } from './useFieldError'
import { resetPasswordSchema, type ResetPasswordValues } from './schemas'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/Field'
import { Alert, Card } from '../../components/ui/Feedback'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { authApi } from '../../services/api/endpoints'

/** Ask for a one-time code, then use it to set a new password. */
export function ForgotPasswordPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const fieldError = useFieldError()
  const [step, setStep] = useState<'email' | 'code'>('email')
  const [delivery, setDelivery] = useState<'email' | 'admin' | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [showPassword, setShowPassword] = useState(false)
  const [asking, setAsking] = useState(false)
  const { register, handleSubmit, formState, trigger, getValues } = useForm<ResetPasswordValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { email: '', code: '', password: '' },
  })

  async function askForCode() {
    if (!(await trigger('email'))) return
    setFormError(null)
    setAsking(true)
    try {
      setDelivery((await authApi.forgotPassword(getValues('email').trim())).delivery)
      setStep('code')
    } catch (error) {
      setFormError(apiErrorMessage(error, t))
    } finally {
      setAsking(false)
    }
  }

  const savePassword = handleSubmit(async values => {
    setFormError(null)
    try {
      await authApi.resetPassword({ email: values.email, code: values.code, new_password: values.password })
      navigate('/login', { replace: true, state: { notice: 'passwordChanged' } })
    } catch (error) {
      setFormError(apiErrorMessage(error, t))
    }
  })

  return (
    <div className="mx-auto w-full max-w-md">
      <Card className="space-y-5">
        <div>
          <h1 className="text-2xl font-bold">{t('auth.forgotTitle')}</h1>
          {step === 'email' && <p className="mt-1 text-ink-muted">{t('auth.forgotIntro')}</p>}
        </div>
        {step === 'code' && delivery && (
          <Alert tone="info">{t(delivery === 'email' ? 'auth.codeEmailed' : 'auth.codeFromAdmin')}</Alert>
        )}
        {formError && <Alert tone="danger">{formError}</Alert>}
        <form
          noValidate
          className="space-y-4"
          onSubmit={event => {
            if (step === 'code') return void savePassword(event)
            event.preventDefault()
            void askForCode()
          }}
        >
          <TextField
            label={t('auth.email')}
            type="email"
            autoComplete="email"
            inputMode="email"
            error={fieldError(formState.errors.email)}
            {...register('email')}
          />
          {step === 'code' && (
            <>
              <TextField
                label={t('auth.code')}
                autoComplete="one-time-code"
                inputMode="numeric"
                maxLength={12}
                error={fieldError(formState.errors.code)}
                {...register('code')}
              />
              <TextField
                label={t('auth.newPassword')}
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                hint={t('auth.passwordHint')}
                error={fieldError(formState.errors.password)}
                trailing={<PasswordToggle shown={showPassword} onToggle={() => setShowPassword(s => !s)} />}
                {...register('password')}
              />
            </>
          )}
          <Button type="submit" size="lg" block loading={asking || formState.isSubmitting}>
            {step === 'email' ? t('auth.getCode') : t('auth.savePassword')}
          </Button>
          <Button
            type="button"
            variant="ghost"
            block
            disabled={asking || formState.isSubmitting}
            onClick={() => {
              setFormError(null)
              setDelivery(null)
              setStep(step === 'email' ? 'code' : 'email')
            }}
          >
            {step === 'email' ? t('auth.haveCode') : t('auth.askAgain')}
          </Button>
        </form>
        <p className="text-sm">
          <Link to="/login" className="font-semibold text-brand underline">
            {t('auth.backToSignIn')}
          </Link>
        </p>
      </Card>
    </div>
  )
}
