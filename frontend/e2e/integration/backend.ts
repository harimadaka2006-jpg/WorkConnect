import { expect, type APIRequestContext, type Page } from '@playwright/test'

export const API = process.env.E2E_API_URL ?? 'http://127.0.0.1:8000/api/v1'

/** Fail fast with a clear message when the backend is not running. */
export async function requireBackend(request: APIRequestContext) {
  let ok = false
  try {
    const health = await request.get(`${API}/health`)
    const db = await request.get(`${API}/health/database`)
    ok = health.ok() && db.ok()
  } catch {
    ok = false
  }
  expect(ok, `Backend or MySQL not reachable at ${API}. Start it with: phase28.ps1 backend`).toBe(true)
}

export function disposableUser() {
  const stamp = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  return {
    fullName: 'E2E Test Worker',
    email: `e2e-wc-${stamp}@example.com`,
    // Random per run; never printed.
    password: `Wc-${crypto.randomUUID()}`,
  }
}

export async function storedRefreshToken(page: Page): Promise<string | null> {
  return page.evaluate(() => window.sessionStorage.getItem('wc.session.refresh'))
}

export async function refreshStatus(request: APIRequestContext, token: string): Promise<number> {
  const response = await request.post(`${API}/auth/refresh`, { data: { refresh_token: token } })
  return response.status()
}
