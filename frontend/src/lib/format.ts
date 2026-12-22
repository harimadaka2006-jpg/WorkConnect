const LOCALES: Record<string, string> = { en: 'en-IN', te: 'te-IN', hi: 'hi-IN' }

export function localeFor(language: string): string {
  return LOCALES[language] ?? 'en-IN'
}

/** Wage amounts arrive as decimal strings; format without float surprises for display. */
export function formatMoney(amount: string, currency: string, language: string): string {
  const value = Number(amount)
  if (!Number.isFinite(value)) return `${amount} ${currency}`
  return new Intl.NumberFormat(localeFor(language), {
    style: 'currency',
    currency,
    maximumFractionDigits: value % 1 === 0 ? 0 : 2,
  }).format(value)
}

export function formatDate(iso: string | null | undefined, language: string): string | null {
  if (!iso) return null
  // Backend timestamps are UTC without an offset.
  const date = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`)
  if (Number.isNaN(date.getTime())) return null
  return new Intl.DateTimeFormat(localeFor(language), { dateStyle: 'medium' }).format(date)
}

/** "2.0" -> 2, "0.5" -> 0.5; null for zero/invalid. */
export function experienceYears(value: string | number | null | undefined): number | null {
  const n = Number(value)
  return Number.isFinite(n) && n > 0 ? Number(n.toFixed(1)) : null
}
