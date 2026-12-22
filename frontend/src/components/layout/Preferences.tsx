import { useTranslation } from 'react-i18next'
import { Monitor, Moon, Sun } from 'lucide-react'
import { LANGUAGES, setLanguage, type LanguageCode } from '../../i18n'
import { useTheme, type ThemePreference } from '../../lib/theme'
import { cn } from '../../lib/cn'

export function LanguageSelect({ compact = false }: { compact?: boolean }) {
  const { t, i18n } = useTranslation()
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className={compact ? 'sr-only' : 'font-semibold'}>{t('nav.language')}</span>
      <select
        value={i18n.resolvedLanguage ?? 'en'}
        onChange={e => setLanguage(e.target.value as LanguageCode)}
        className="min-h-10 rounded-lg border border-line bg-surface-raised px-2 text-ink"
      >
        {LANGUAGES.map(l => (
          <option key={l.code} value={l.code} lang={l.code}>
            {l.label}
          </option>
        ))}
      </select>
    </label>
  )
}

const THEME_ICONS: Record<ThemePreference, typeof Sun> = { light: Sun, dark: Moon, system: Monitor }
const ORDER: ThemePreference[] = ['light', 'dark', 'system']

/** Cycles light -> dark -> device setting. */
export function ThemeToggle() {
  const { t } = useTranslation()
  const { theme, setTheme } = useTheme()
  const Icon = THEME_ICONS[theme]
  const label = t(`nav.theme${theme[0].toUpperCase()}${theme.slice(1)}`)
  return (
    <button
      type="button"
      onClick={() => setTheme(ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length])}
      className="inline-flex min-h-10 min-w-10 items-center justify-center rounded-lg border border-line bg-surface-raised text-ink hover:bg-surface-sunken"
      aria-label={`${t('nav.theme')}: ${label}`}
      title={`${t('nav.theme')}: ${label}`}
    >
      <Icon aria-hidden className="size-5" />
    </button>
  )
}

export function ThemeChooser() {
  const { t } = useTranslation()
  const { theme, setTheme } = useTheme()
  return (
    <fieldset className="flex flex-wrap gap-2">
      <legend className="mb-2 text-sm font-semibold">{t('nav.theme')}</legend>
      {ORDER.map(option => {
        const Icon = THEME_ICONS[option]
        return (
          <label
            key={option}
            className={cn(
              'flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border px-3',
              theme === option ? 'border-brand bg-brand-soft' : 'border-line bg-surface-raised',
            )}
          >
            <input type="radio" name="theme" value={option} checked={theme === option} onChange={() => setTheme(option)} className="accent-[var(--brand)]" />
            <Icon aria-hidden className="size-4" />
            {t(`nav.theme${option[0].toUpperCase()}${option.slice(1)}`)}
          </label>
        )
      })}
    </fieldset>
  )
}
