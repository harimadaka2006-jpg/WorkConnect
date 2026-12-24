import { useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useSession } from '../auth/SessionProvider'
import { codeField, loginSchema } from '../auth/schemas'
import { accountKeys, useEmailVerification } from './queries'
import { Alert, Card, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/Field'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { authApi } from '../../services/api/endpoints'
import type { EmailVerificationStatus } from '../../types/contracts'

function ChangeEmail({ onChanged }: { onChanged: (status: EmailVerificationStatus) => void }) {
  const { t } = useTranslation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [invalid, setInvalid] = useState(false)
  const change = useMutation({ mutationFn: authApi.changeUnverifiedEmail, onSuccess: onChanged })
  function submit(event: FormEvent) {
    event.preventDefault()
    const parsed = loginSchema.shape.email.safeParse(email)
    setInvalid(!parsed.success)
    if (parsed.success && password) change.mutate({ email: parsed.data, password })
  }
  return (
    <form noValidate onSubmit={submit} className="space-y-4 border-t border-line pt-4">
      <TextField
        label={t('verifyEmail.correctEmail')}
        type="email"
        autoComplete="email"
        value={email}
        error={invalid ? t('validation.email') : undefined}
        onChange={e => setEmail(e.target.value)}
      />
      <TextField
        label={t('auth.password')}
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={e => setPassword(e.target.value)}
      />
      {change.isError && <Alert tone="danger">{apiErrorMessage(change.error, t)}</Alert>}
      <Button type="submit" variant="secondary" block disabled={!password} loading={change.isPending}>
        {t('verifyEmail.saveEmail')}
      </Button>
    </form>
  )
}

export function VerifyEmailPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { user, replaceUser } = useSession()
  const status = useEmailVerification()
  const [code, setCode] = useState('')
  const [invalid, setInvalid] = useState(false)
  const [changing, setChanging] = useState(false)

  function update(next: EmailVerificationStatus) {
    queryClient.setQueryData(accountKeys.emailVerification, next)
    if (user) replaceUser({ ...user, email: next.email, is_email_verified: next.verified })
  }

  const confirm = useMutation({ mutationFn: authApi.confirmEmail, onSuccess: update })
  const send = useMutation({ mutationFn: authApi.sendEmailCode, onSuccess: update })

  function submit(event: FormEvent) {
    event.preventDefault()
    const parsed = codeField.safeParse(code)
    setInvalid(!parsed.success)
    if (parsed.success) confirm.mutate(parsed.data)
  }

  return (
    <div className="mx-auto w-full max-w-md">
      <Card className="space-y-4">
        <h1 className="text-2xl font-bold">{t('verifyEmail.title')}</h1>
        {user?.is_email_verified ? (
          <Alert tone="info">{t('verifyEmail.done')}</Alert>
        ) : status.isPending ? (
          <Skeleton className="h-40 w-full" />
        ) : status.isError ? (
          <Alert tone="danger">{apiErrorMessage(status.error, t)}</Alert>
        ) : !status.data.available ? (
          <Alert tone="info">{t('verifyEmail.unavailable')}</Alert>
        ) : (
          <>
            <p className="break-words text-ink-muted">{t('verifyEmail.codeSentTo', { email: status.data.email })}</p>
            <form noValidate onSubmit={submit} className="space-y-4">
              <TextField
                label={t('auth.code')}
                autoComplete="one-time-code"
                inputMode="numeric"
                maxLength={12}
                value={code}
                error={invalid ? t('validation.code') : undefined}
                onChange={e => setCode(e.target.value)}
              />
              {confirm.isError && <Alert tone="danger">{apiErrorMessage(confirm.error, t)}</Alert>}
              <Button type="submit" size="lg" block loading={confirm.isPending}>
                {t('verifyEmail.confirm')}
              </Button>
            </form>
            {send.isError && <Alert tone="danger">{apiErrorMessage(send.error, t)}</Alert>}
            {send.isSuccess && <Alert tone="info">{t('verifyEmail.sent')}</Alert>}
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" loading={send.isPending} onClick={() => send.mutate()}>
                {t('verifyEmail.send')}
              </Button>
              <Button variant="ghost" size="sm" aria-expanded={changing} onClick={() => setChanging(open => !open)}>
                {t('verifyEmail.wrongEmail')}
              </Button>
            </div>
            {changing && (
              <ChangeEmail
                onChanged={next => {
                  update(next)
                  setChanging(false)
                  setCode('')
                  confirm.reset()
                }}
              />
            )}
          </>
        )}
      </Card>
    </div>
  )
}
