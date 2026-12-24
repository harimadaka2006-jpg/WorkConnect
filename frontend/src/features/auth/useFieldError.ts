import type { FieldError } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { PASSWORD_MAX, PASSWORD_MIN } from './schemas'

export function useFieldError() {
  const { t } = useTranslation()
  return (error?: FieldError) => {
    const message = error?.message
    if (!message) return undefined
    // Our zod messages are i18n keys; server messages are shown as sent.
    if (!message.startsWith('validation.')) return message
    return t(message, { count: message === 'validation.passwordMin' ? PASSWORD_MIN : PASSWORD_MAX })
  }
}
