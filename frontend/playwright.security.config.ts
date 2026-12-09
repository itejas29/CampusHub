import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './security-e2e', workers: 1, fullyParallel: false,
  timeout: 60000, expect: { timeout: 15000 },
  reporter: [['list']],
  use: { actionTimeout: 15000, navigationTimeout: 20000, baseURL: 'http://127.0.0.1:5182', channel: process.env.CI ? undefined : 'chrome', trace: 'retain-on-failure' },
  webServer: [
    { command: 'sh e2e/start-api.sh', url: 'http://127.0.0.1:8110/docs', timeout: 300000, reuseExistingServer: process.env.CAMPUSHUB_REUSE_SECURITY_SERVER === '1',
      env: { E2E_API_PORT: '8110', E2E_WORK_DIR: '/tmp/campushub-security-e2e', MALWARE_SCAN_MODE: 'disabled' } },
    { command: 'npm run build && node scripts/serve-output.mjs', url: 'http://127.0.0.1:5182', timeout: 180000, reuseExistingServer: process.env.CAMPUSHUB_REUSE_SECURITY_SERVER === '1',
      env: { CAMPUSHUB_PREVIEW_PORT: '5182', CAMPUSHUB_SECURE_PREVIEW_API: 'http://127.0.0.1:8110' } },
  ],
});
