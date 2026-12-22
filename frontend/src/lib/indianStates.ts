/** The 28 states and 8 union territories of India, as stored in `state` fields. */
export const INDIAN_STATES = [
  'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 'Goa', 'Gujarat', 'Haryana',
  'Himachal Pradesh', 'Jharkhand', 'Karnataka', 'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur',
  'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana',
  'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal',
] as const

export const UNION_TERRITORIES = [
  'Andaman and Nicobar Islands', 'Chandigarh', 'Dadra and Nagar Haveli and Daman and Diu', 'Delhi',
  'Jammu and Kashmir', 'Ladakh', 'Lakshadweep', 'Puducherry',
] as const

const ALL: readonly string[] = [...INDIAN_STATES, ...UNION_TERRITORIES]
const squash = (value: string) => value.toLowerCase().replace(/&/g, 'and').replace(/[^a-z]/g, '')

// Common short forms and old names people type.
const ALIASES: Record<string, string> = {
  ap: 'Andhra Pradesh', ts: 'Telangana', tg: 'Telangana', tn: 'Tamil Nadu', ka: 'Karnataka', kl: 'Kerala',
  mh: 'Maharashtra', up: 'Uttar Pradesh', mp: 'Madhya Pradesh', hp: 'Himachal Pradesh', wb: 'West Bengal',
  jk: 'Jammu and Kashmir', jandk: 'Jammu and Kashmir', orissa: 'Odisha', pondicherry: 'Puducherry', uttaranchal: 'Uttarakhand',
  newdelhi: 'Delhi', nctofdelhi: 'Delhi', nationalcapitalterritoryofdelhi: 'Delhi', andamanandnicobar: 'Andaman and Nicobar Islands',
}
const BY_KEY = new Map<string, string>([...ALL.map(name => [squash(name), name] as [string, string]), ...Object.entries(ALIASES)])

/**
 * The official name for a typed state ("andhrapradesh", "AP", " andhra  pradesh"
 * all give "Andhra Pradesh"), or null when it is not recognised.
 */
export function canonicalState(value: string | null | undefined): string | null {
  if (!value) return null
  return BY_KEY.get(squash(value)) ?? null
}

/** Canonical name when recognised, otherwise the value as it was saved. */
export function displayState(value: string | null | undefined): string {
  return canonicalState(value) ?? (value ?? '').trim()
}
