import { test, expect } from '@playwright/test';
import { signIn } from '../e2e/helpers';

test('production bundle runs all student pages with an enforced policy and local assets', async ({ page }) => {
  const violations: string[] = [], external: string[] = [];
  await page.exposeFunction('recordViolation', (directive: string) => violations.push(directive));
  await page.addInitScript(() => document.addEventListener('securitypolicyviolation', e => {
    (window as unknown as { recordViolation: (s: string) => void }).recordViolation(e.effectiveDirective);
  }));
  page.on('request', request => { const u = new URL(request.url()); if (u.protocol.startsWith('http') && u.origin !== 'http://127.0.0.1:5182') external.push(u.origin); });
  const response = await page.goto('/login');
  expect(response?.headers()['content-security-policy']).toContain("'strict-dynamic'");
  expect(response?.headers()['content-security-policy-report-only']).toBeUndefined();
  await signIn(page, 'aarav.desai.001@campushub.example.com');
  for (const route of ['/internships', '/academics/nptel', '/academics/minors', '/profile']) {
    await page.goto(route); await page.waitForLoadState('networkidle');
    await expect(page.getByText('Something went wrong', { exact: true })).toHaveCount(0);
    await expect(page.locator('main')).toBeVisible();
  }
  expect(violations).toEqual([]);
  expect(external).toEqual([]);
});

test('the browser blocks injected inline execution and off-site data requests', async ({ page }) => {
  await page.goto('/login');
  await page.evaluate(() => {
    const script = document.createElement('script');
    try { script.textContent = 'window.__untrustedExecuted = true'; document.body.append(script); } catch { /* Trusted Types blocked the sink. */ }
  });
  expect(await page.evaluate(() => (window as unknown as { __untrustedExecuted?: boolean }).__untrustedExecuted)).toBeUndefined();
  const blocked = await page.evaluate(async () => {
    try { await fetch('https://unapproved.example.invalid/collect'); return false; } catch { return true; }
  });
  expect(blocked).toBe(true);
});

test('HoD student oversight and role administration work under the policy', async ({ page }) => {
  await signIn(page, 'neha.kapoor@campushub.example.com');
  await page.goto('/admin/students'); await expect(page.getByRole('columnheader', { name: 'Group', exact: true })).toBeVisible();
  await page.goto('/admin/roles'); await expect(page.getByRole('heading', { name: /coordinators and mentors|Role assignments/ }).first()).toBeVisible();
});
