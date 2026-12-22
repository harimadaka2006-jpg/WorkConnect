import { expect, test, type Browser, type Page } from '@playwright/test'
import { disposableUser, requireBackend } from './backend'

/**
 * Phase 3.4-3.14 integration against the REAL backend: onboarding, profile and
 * skills, posting a job (with the AI category suggestion or its fallback),
 * moderation visibility, and cleanup.
 *
 * The full hiring flow (approve -> publish -> apply -> shortlist ->
 * notification) needs an administrator account. Set E2E_ADMIN_EMAIL and
 * E2E_ADMIN_PASSWORD to run it; otherwise those steps are skipped and the
 * draft job is cancelled at the end.
 */
test.describe.configure({ mode: 'serial' })

const employer = disposableUser()
const worker = { ...disposableUser(), fullName: 'E2E Test Applicant' }
const stamp = Date.now().toString(36)
const jobTitle = `E2E mason helper ${stamp}`
const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD

let employerPage: Page
let workerPage: Page
let published = false

async function registerInUi(browser: Browser, user: typeof employer): Promise<Page> {
  const page = await (await browser.newContext()).newPage()
  await page.goto('/register')
  await page.getByLabel('Full name').fill(user.fullName)
  await page.getByLabel('Email').fill(user.email)
  await page.getByLabel('Password', { exact: true }).fill(user.password)
  const register = page.waitForResponse(r => r.url().endsWith('/auth/register'))
  await page.getByRole('button', { name: 'Create account' }).click()
  expect((await register).status()).toBe(201)
  await expect(page).toHaveURL(/\/welcome$/)
  return page
}

test.beforeAll(async ({ request }) => {
  await requireBackend(request)
})

test.afterAll(async () => {
  await employerPage?.context().close()
  await workerPage?.context().close()
})

test('onboarding saves language, a skill and location to the profile', async ({ browser }) => {
  employerPage = await registerInUi(browser, employer)
  const page = employerPage
  // Step 1: language (saved to preferred_language).
  const langSaved = page.waitForResponse(r => r.url().endsWith('/profiles/me') && r.request().method() === 'PATCH')
  await page.getByRole('button', { name: 'తెలుగు' }).click()
  expect((await langSaved).status()).toBe(200)
  await expect(page.getByRole('heading', { name: 'మీ భాష ఎంచుకోండి' })).toBeVisible()
  await page.getByRole('button', { name: 'English' }).click()
  await expect(page.getByRole('heading', { name: 'Choose your language' })).toBeVisible()
  await page.getByRole('button', { name: 'Continue' }).click()

  // Step 2: skills from the real catalogue.
  await page.getByRole('button', { name: 'Construction', exact: true }).click()
  const firstSkill = page.getByRole('region', { name: /Add from the skill list/ }).getByRole('listitem').first().getByRole('button')
  await expect(firstSkill).toBeVisible()
  const added = page.waitForResponse(r => r.url().endsWith('/profiles/me/skills') && r.request().method() === 'POST')
  await firstSkill.click()
  expect((await added).status()).toBe(201)
  await expect(page.getByTestId('my-skill')).toHaveCount(1)
  await page.getByRole('button', { name: 'Continue' }).click()

  // Step 3: location.
  await page.getByLabel('City').fill('Guntur')
  await page.getByLabel('State').selectOption('Andhra Pradesh')
  await page.getByRole('button', { name: 'Save and finish' }).click()
  await expect(page.getByRole('heading', { name: `Hello, ${employer.fullName}` })).toBeVisible()

  await page.goto('/profile')
  await expect(page.getByText('Guntur, Andhra Pradesh')).toBeVisible()
  await expect(page.getByTestId('completeness')).toBeVisible()
})

test('posting a job saves a draft that waits for review', async () => {
  const page = employerPage
  await page.goto('/post')
  await page.getByLabel('Job title').fill(jobTitle)
  await page.getByLabel('Describe the work').fill('Helping the mason with brick work and plastering for a two floor house. Tools provided.')
  const classify = page.waitForResponse(r => r.url().endsWith('/ai/classify'))
  await page.getByRole('button', { name: 'Continue' }).click()
  const status = (await classify).status()
  if (status !== 200) {
    test.info().annotations.push({ type: 'warning', description: `AI classify returned ${status}; manual category used` })
    await expect(page.getByText(/Category suggestions are unavailable|Too many attempts/)).toBeVisible()
  }
  await page.getByRole('button', { name: 'Construction', exact: true }).click()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByLabel('Pay (₹)').fill('750')
  await page.getByLabel('Workers needed').fill('2')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByLabel('Work location').fill('Brodipet')
  await page.getByLabel('City').fill('Guntur')
  await page.getByLabel('State').selectOption('Andhra Pradesh')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('heading', { name: jobTitle })).toBeVisible()
  const created = page.waitForResponse(r => r.url().endsWith('/api/v1/jobs') && r.request().method() === 'POST')
  await page.getByRole('button', { name: 'Save and send for review' }).click()
  const response = await created
  expect(response.status()).toBe(201)
  const body = (await response.json()) as { status: string; moderation_status: string; category: string }
  expect(body).toMatchObject({ status: 'draft', category: 'Construction', state: 'Andhra Pradesh' })
  await expect(page).toHaveURL(/\/my-work\/postings$/)
  const card = page.getByRole('article').filter({ hasText: jobTitle })
  await expect(card).toBeVisible()
  await expect(card.getByText('Draft', { exact: true })).toBeVisible()
})

test('a draft job is not visible to workers', async ({ browser }) => {
  workerPage = await registerInUi(browser, worker)
  await workerPage.getByRole('button', { name: 'Set up later' }).click()
  await workerPage.goto(`/search?mode=browse&q=${encodeURIComponent(jobTitle)}`)
  await expect(workerPage.getByText('No jobs match these filters.')).toBeVisible()
})

test('admin approves, employer publishes, worker saves and applies, employer shortlists and hires', async ({ browser }) => {
  test.skip(!ADMIN_EMAIL || !ADMIN_PASSWORD, 'Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD to run the hiring flow')
  const admin = await (await browser.newContext()).newPage()
  await admin.goto('/login')
  await admin.getByLabel('Email').fill(ADMIN_EMAIL!)
  await admin.getByLabel('Password', { exact: true }).fill(ADMIN_PASSWORD!)
  await admin.getByRole('button', { name: 'Sign in' }).click()
  await expect(admin).not.toHaveURL(/\/login$/)
  await admin.goto('/admin')
  await admin.getByRole('button', { name: jobTitle }).click()
  const review = admin.getByTestId('admin-review')
  await expect(review.getByRole('heading', { name: jobTitle })).toBeVisible()
  const moderated = admin.waitForResponse(r => r.url().includes('/moderation'))
  await review.getByRole('button', { name: 'Approve' }).click()
  expect((await moderated).status()).toBe(200)
  await admin.context().close()

  const page = employerPage
  await page.goto('/my-work/postings')
  const card = page.getByRole('article').filter({ hasText: jobTitle })
  await card.getByRole('button', { name: 'Publish now' }).click()
  const publish = page.waitForResponse(r => r.url().endsWith('/publish'))
  await page.getByRole('button', { name: 'Publish', exact: true }).click()
  expect((await publish).status()).toBe(200)
  await expect(card.getByText('Open', { exact: true })).toBeVisible()
  published = true

  const w = workerPage
  await w.goto(`/search?mode=browse&q=${encodeURIComponent(jobTitle)}`)
  await w.getByRole('link', { name: jobTitle }).click()
  await w.getByRole('button', { name: 'Save', pressed: false }).click()
  await expect(w.getByRole('button', { name: 'Saved', pressed: true })).toBeVisible()
  await w.getByRole('button', { name: 'Apply now' }).click()
  await w.getByLabel('Message to employer (optional)').fill('I have 3 years of masonry work. I can start Monday.')
  const applied = w.waitForResponse(r => r.url().endsWith('/applications') && r.request().method() === 'POST')
  await w.getByRole('button', { name: 'Send application' }).click()
  expect((await applied).status()).toBe(201)
  await expect(w.getByTestId('application-status')).toContainText('Pending')

  await page.goto('/notifications')
  await expect(page.getByTestId('notification').first()).toContainText('New application received')
  await page.getByTestId('notification').first().click()
  await expect(page).toHaveURL(/\/applicants$/)
  const applicant = page.getByTestId('applicant').first()
  await expect(applicant).toContainText(worker.fullName)
  await applicant.getByRole('button', { name: 'Shortlist' }).click()
  await page.getByLabel('Note to the applicant (optional)').fill('Please bring your own tools.')
  const reviewed = page.waitForResponse(r => r.url().endsWith('/review'))
  await page.getByRole('dialog').getByRole('button', { name: 'Shortlist' }).click()
  expect((await reviewed).status()).toBe(200)

  await w.goto('/my-work')
  await expect(w.getByRole('article').filter({ hasText: jobTitle })).toContainText('Shortlisted')
  await expect(w.getByText('Please bring your own tools.')).toBeVisible()
  await expect(w.getByTestId('shared-phone')).toHaveCount(0)

  // Hiring exchanges phone numbers. Neither account registered with one.
  const digits = () => `9${Math.floor(Math.random() * 1e9).toString().padStart(9, '0')}`
  const employerPhone = digits()
  const workerPhone = digits()
  await applicant.getByRole('button', { name: 'Accept' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Your phone number').fill(employerPhone)
  await dialog.getByRole('button', { name: 'Save number' }).click()
  await expect(dialog.getByText(`Your number: +91${employerPhone}`)).toBeVisible()
  await dialog.getByRole('button', { name: 'Accept', exact: true }).click()
  await expect(applicant.getByTestId('shared-phone')).toContainText('Not added yet')

  await w.reload()
  await expect(w.getByRole('link', { name: `+91${employerPhone}` })).toBeVisible()
  await w.getByLabel('Your phone number').fill(workerPhone)
  await w.getByRole('button', { name: 'Save number' }).click()
  await expect(w.getByLabel('Your phone number')).toHaveCount(0)
  await page.reload()
  await expect(applicant.getByRole('link', { name: `+91${workerPhone}` })).toBeVisible()
})

test('cleanup: the test job is taken down', async () => {
  const page = employerPage
  await page.goto('/my-work/postings')
  const card = page.getByRole('article').filter({ hasText: jobTitle })
  const action = published ? 'Close job' : 'Cancel job'
  await card.getByRole('button', { name: action }).click()
  const changed = page.waitForResponse(r => r.url().endsWith('/status'))
  await page.getByRole('dialog').getByRole('button', { name: action }).click()
  expect((await changed).status()).toBe(200)
  await expect(card.getByText(published ? 'Closed' : 'Cancelled', { exact: true })).toBeVisible()
})
