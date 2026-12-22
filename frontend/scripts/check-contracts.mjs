// Compare the running backend's OpenAPI document with the snapshot the
// frontend types were generated from (../backend_openapi.json). Any drift means
// src/types/contracts.ts must be regenerated before building on it.
// Usage: npm run check:contracts  (backend must be running in development mode)
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const snapshotPath = resolve(here, '..', '..', 'backend_openapi.json')
const base = (process.env.E2E_API_URL ?? 'http://127.0.0.1:8000/api/v1').replace(/\/api\/v1\/?$/, '')

const snapshot = JSON.parse(readFileSync(snapshotPath, 'utf8'))
let live
try {
  const res = await fetch(`${base}/openapi.json`)
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  live = await res.json()
} catch (error) {
  console.error(`Could not fetch ${base}/openapi.json (${error.message}). Is the backend running with APP_ENV=development?`)
  process.exit(2)
}

const ops = doc => new Set(Object.entries(doc.paths).flatMap(([p, o]) => Object.keys(o).map(m => `${m.toUpperCase()} ${p}`)))
const schemas = doc => doc.components?.schemas ?? {}
const problems = []
const [a, b] = [ops(snapshot), ops(live)]
for (const op of b) if (!a.has(op)) problems.push(`New endpoint not in snapshot: ${op}`)
for (const op of a) if (!b.has(op)) problems.push(`Endpoint removed from backend: ${op}`)
const [sa, sb] = [schemas(snapshot), schemas(live)]
for (const name of new Set([...Object.keys(sa), ...Object.keys(sb)])) {
  if (JSON.stringify(sa[name]) !== JSON.stringify(sb[name])) problems.push(`Schema changed: ${name}`)
}
if (problems.length) {
  console.error(`Contract drift (${problems.length}):\n - ${problems.join('\n - ')}`)
  process.exit(1)
}
console.log(`Contracts match: ${b.size} endpoints, ${Object.keys(sb).length} schemas.`)
