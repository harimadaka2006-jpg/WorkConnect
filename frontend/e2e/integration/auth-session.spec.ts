import { expect, test } from '@playwright/test'
import { API, disposableUser, refreshStatus, requireBackend, storedRefreshToken } from './backend'

/**
 * Phase 3.3 integration: registration, session restore, token refresh under
 * concurrency, guards and sign-out against the real backend.
 */
test.describe.configure({ mode: 'serial' })

const user = disposableUser()

test.beforeAll(async ({ request }) => {
  await requireBackend(request)
})

test('public home page loads jobs and the 15 official categories from the backend', async ({ page, request }) => {
  const categories = (await (await request.get(`${API}/skills/categories`)).json()) as string[]
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Find work near you' })).toBeVisible()
  const section = page.getByRole('region', { name: 'Browse by category' })
  await expect(section.getByRole('link')).toHaveCount(categories.length)
  // Latest jobs: either real cards or the honest empty state (smoke tests clean up their jobs).
  await expect(page.getByTestId('job-card').first().or(page.getByText('No jobs are open right now.'))).toBeVisible()
})

test('registers a new account and lands signed in', async ({ page }) => {
  await page.goto('/register')
  await page.getByLabel('Full name').fill(user.fullName)
  await page.getByLabel('Email').fill(user.email)
  await page.getByLabel('Password', { exact: true }).fill(user.password)
  const register = page.waitForResponse(r => r.url().endsWith('/auth/register'))
  await page.getByRole('button', { name: 'Create account' }).click()
  expect((await register).status()).toBe(201)
  // New accounts start the short setup; it can be skipped.
  await expect(page).toHaveURL(/\/welcome$/)
  await page.getByRole('button', { name: 'Set up later' }).click()
  await expect(page.getByRole('heading', { name: `Hello, ${user.fullName}` })).toBeVisible()
  expect(await storedRefreshToken(page)).toBeTruthy()
  // The access token must never be persisted.
  const persisted = await page.evaluate(() => JSON.stringify({ ...window.localStorage, ...window.sessionStorage }))
  expect(persisted).not.toMatch(/eyJ[\w-]+\.[\w-]+\./)
})

test('stays signed in after a reload and rotates the refresh token once', async ({ page }) => {
  await signIn(page)
  const before = await storedRefreshToken(page)
  const refreshes: number[] = []
  page.on('response', r => { if (r.url().endsWith('/auth/refresh')) refreshes.push(r.status()) })
  await page.reload()
  await expect(page.getByRole('heading', { name: `Hello, ${user.fullName}` })).toBeVisible()
  expect(refreshes).toEqual([200])
  expect(await storedRefreshToken(page)).not.toBe(before)
})

test('concurrent requests with an expired access token share a single refresh', async ({ page }) => {
  await signIn(page)
  const refreshes: number[] = []
  page.on('response', r => { if (r.url().endsWith('/auth/refresh')) refreshes.push(r.status()) })
  await page.evaluate(() => (window as unknown as { __wcTest: { expireAccessToken(): void } }).__wcTest.expireAccessToken())
  const statuses = await page.evaluate(() => (window as unknown as { __wcTest: { concurrentMe(): Promise<number[]> } }).__wcTest.concurrentMe())
  expect(statuses).toEqual([200, 200])
  // One refresh only; two would trip the backend's reuse detection and revoke the family.
  expect(refreshes).toEqual([200])
  await page.goto('/profile')
  await expect(page.getByTestId('profile-name')).toHaveText(user.fullName)
})

test('guards: admin pages redirect a normal user, protected pages need sign-in', async ({ page, browser }) => {
  await signIn(page)
  await page.goto('/admin')
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByText('You do not have permission to do this.')).toBeVisible()

  const anonymous = await browser.newPage()
  await anonymous.goto('/my-work')
  await expect(anonymous).toHaveURL(/\/login$/)
  await anonymous.close()
})

test('signing out here revokes this session on the server', async ({ page, request }) => {
  await signIn(page)
  const token = await storedRefreshToken(page)
  await page.goto('/settings')
  await page.getByRole('button', { name: 'Sign out on this device' }).click()
  await expect(page).toHaveURL(/\/login$/)
  expect(await storedRefreshToken(page)).toBeNull()
  expect(await refreshStatus(request, token!)).toBe(401)
})

test('signing out on all devices revokes other sessions too', async ({ page, browser, request }) => {
  await signIn(page)
  const other = await browser.newPage()
  await signIn(other)
  const otherToken = await storedRefreshToken(other)
  await page.goto('/settings')
  await page.getByRole('button', { name: 'Sign out on all devices' }).click()
  await page.getByRole('button', { name: 'Yes, sign out everywhere' }).click()
  await expect(page).toHaveURL(/\/login$/)
  expect(await refreshStatus(request, otherToken!)).toBe(401)
  await other.close()
})

async function signIn(page: import('@playwright/test').Page) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(user.email)
  await page.getByLabel('Password', { exact: true }).fill(user.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: `Hello, ${user.fullName}` })).toBeVisible()
}
