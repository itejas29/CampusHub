import { expect, test } from '@playwright/test';
import { signIn } from './helpers';

test('an interrupted identity check preserves the session for a page reload', async ({ page }) => {
  await signIn(page, 'ananya.menon.911@campushub.example.com');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await page.route('**/api/v1/auth/me', route => route.abort('failed'));
  await page.reload();
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
  // A network interruption must not erase credentials or revoke the session.
  expect(await page.evaluate(() => Boolean(sessionStorage.getItem('campushub.access')))).toBe(true);
  await page.unroute('**/api/v1/auth/me');
  await page.reload();
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
});
