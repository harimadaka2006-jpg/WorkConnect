import { expect, test } from '@playwright/test'
import { requireBackend } from './backend'

test.beforeAll(async ({ request }) => {
  await requireBackend(request)
})

test('mobile shows the five-tab bottom navigation and no sidebar', async ({ page }) => {
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Main navigation' })
  const visible = nav.filter({ visible: true })
  await expect(visible).toHaveCount(1)
  for (const label of ['Home', 'Search', 'Post', 'My Work', 'Profile']) {
    await expect(visible.getByRole('link', { name: label })).toBeVisible()
  }
  await visible.getByRole('link', { name: 'Search' }).click()
  await expect(page).toHaveURL(/\/search/)
})

test('tap targets in the bottom bar are at least 44px tall', async ({ page }) => {
  await page.goto('/')
  const links = page.getByRole('navigation', { name: 'Main navigation' }).filter({ visible: true }).getByRole('link')
  for (const box of await Promise.all((await links.all()).map(l => l.boundingBox()))) {
    expect(box!.height).toBeGreaterThanOrEqual(44)
  }
})
