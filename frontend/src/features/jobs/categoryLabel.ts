import type { TFunction } from 'i18next'

/** Translate a catalogue category; free-text categories are shown as written. */
export function categoryLabel(t: TFunction, name: string | null | undefined): string {
  if (!name) return ''
  if (/[.:]/.test(name)) return name
  return t(`categories.${name}`, { defaultValue: name })
}
