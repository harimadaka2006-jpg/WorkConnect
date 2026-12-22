import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from '../locales/en.json'

export const LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'te', label: 'తెలుగు' },
  { code: 'hi', label: 'हिन्दी' },
] as const
export type LanguageCode = (typeof LANGUAGES)[number]['code']

const STORAGE_KEY = 'wc.language'

function isLanguage(value: unknown): value is LanguageCode {
  return LANGUAGES.some(l => l.code === value)
}

/** Interface language only; not sensitive, so localStorage is fine. */
export function initialLanguage(): LanguageCode {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY)
    if (isLanguage(stored)) return stored
  } catch {
    // ignore
  }
  const browser = (typeof navigator !== 'undefined' ? navigator.language : 'en').slice(0, 2)
  return isLanguage(browser) ? browser : 'en'
}

// Telugu and Hindi load on demand so English-only visits download less.
const LOADERS: Record<Exclude<LanguageCode, 'en'>, () => Promise<{ default: Record<string, unknown> }>> = {
  te: () => import('../locales/te.json'),
  hi: () => import('../locales/hi.json'),
}

export async function loadLanguage(code: LanguageCode): Promise<void> {
  if (code === 'en' || i18n.hasResourceBundle(code, 'translation')) return
  const bundle = await LOADERS[code]()
  i18n.addResourceBundle(code, 'translation', bundle.default, true, true)
}

export function setLanguage(code: LanguageCode) {
  try {
    window.localStorage.setItem(STORAGE_KEY, code)
  } catch {
    // ignore
  }
  loadLanguage(code)
    .catch(() => undefined)
    .finally(() => void i18n.changeLanguage(code))
}

i18n.on('languageChanged', lng => {
  if (typeof document !== 'undefined') document.documentElement.lang = lng
})

const startLanguage = initialLanguage()

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en } },
  partialBundledLanguages: true,
  lng: 'en',
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
  returnNull: false,
})

/** Resolves once the saved language's texts are loaded (English is built in). */
export const i18nReady: Promise<void> = loadLanguage(startLanguage)
  .then(() => i18n.changeLanguage(startLanguage))
  .then(() => undefined)
  .catch(() => undefined)

export default i18n
