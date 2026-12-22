import { expect, test } from '@playwright/test'
import { API, disposableUser, requireBackend } from './backend'

/**
 * Discovery against the real backend and AI service. AI checks accept a 503
 * only when the inference service is down, and then assert the fallback UI.
 */
test.describe.configure({ mode: 'serial' })

test.beforeAll(async ({ request }) => {
  await requireBackend(request)
})

test('browse filters send pay period with minimum pay and get a valid response', async ({ page }) => {
  await page.goto('/search?mode=browse')
  await page.locator('summary', { hasText: 'Filters' }).click()
  const minPay = page.getByLabel('Minimum pay (₹)')
  await expect(minPay).toBeDisabled()
  await page.getByLabel('Pay period').selectOption('daily')
  await minPay.fill('1')
  const response = page.waitForResponse(r => r.url().includes('/jobs?') && r.url().includes('min_wage=1'))
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const r = await response
  expect(r.status()).toBe(200)
  expect(r.url()).toContain('wage_type=daily')
  await expect(page.getByText(/jobs? found/)).toBeVisible()
})

test('smart search and recommendations work for a signed-in user (or fall back clearly)', async ({ page, request }) => {
  const user = disposableUser()
  const reg = await request.post(`${API}/auth/register`, {
    data: { full_name: user.fullName, email: user.email, password: user.password },
  })
  expect(reg.status()).toBe(201)

  await page.goto('/login')
  await page.getByLabel('Email').fill(user.email)
  await page.getByLabel('Password', { exact: true }).fill(user.password)
  const recs = page.waitForResponse(r => r.url().endsWith('/ai/recommendations'))
  await page.getByRole('button', { name: 'Sign in' }).click()
  const recsStatus = (await recs).status()
  expect([200, 503]).toContain(recsStatus)

  await page.goto('/search?mode=ai')
  await page.getByLabel('What work are you looking for?').fill('paddy harvesting')
  const search = page.waitForResponse(r => r.url().endsWith('/ai/search'))
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const status = (await search).status()
  if (status === 503) {
    test.info().annotations.push({ type: 'warning', description: 'AI service unavailable; fallback UI verified instead' })
    await expect(page.getByRole('button', { name: 'Browse all' }).last()).toBeVisible()
  } else {
    expect(status).toBe(200)
    await expect(page.getByText(/relevant jobs?|No relevant jobs found/).first()).toBeVisible()
  }
  // Results are cached: submitting the same search again must not call the AI again.
  let again = 0
  page.on('request', r => { if (r.url().endsWith('/ai/search')) again++ })
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.waitForTimeout(500)
  expect(again).toBe(0)
})

test('job details page shows a missing job as unavailable', async ({ page }) => {
  await page.goto('/jobs/999999999')
  await expect(page.getByText('This job is no longer available.')).toBeVisible()
})

test('interface language switches to Telugu and Hindi', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Language').first().selectOption('te')
  await expect(page.getByRole('heading', { name: 'మీ దగ్గర పని వెతకండి' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'te')
  await page.getByLabel('భాష').first().selectOption('hi')
  await expect(page.getByRole('heading', { name: 'अपने पास काम खोजें' })).toBeVisible()
})
