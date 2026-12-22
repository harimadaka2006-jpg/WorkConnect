import { describe, expect, it } from 'vitest'
import en from './en.json'
import te from './te.json'
import hi from './hi.json'

function keys(obj: object, prefix = ''): string[] {
  return Object.entries(obj).flatMap(([k, v]) => (v && typeof v === 'object' ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`]))
}

describe('translations', () => {
  it.each([['te', te], ['hi', hi]])('%s has exactly the English keys', (_, locale) => {
    expect(keys(locale).sort()).toEqual(keys(en).sort())
  })
  it.each([['te', te], ['hi', hi]])('%s keeps every {{placeholder}}', (_, locale) => {
    const flat = (o: object) => Object.fromEntries(keys(o).map(k => [k, k.split('.').reduce<unknown>((a, p) => (a as Record<string, unknown>)[p], o)]))
    const source = flat(en)
    const target = flat(locale)
    for (const [key, value] of Object.entries(source)) {
      const vars = String(value).match(/{{\w+}}/g) ?? []
      for (const v of vars) expect(String(target[key]), key).toContain(v)
    }
  })
})
