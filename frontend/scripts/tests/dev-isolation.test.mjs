import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isolatedEnvironment } from '../dev-isolated.mjs';

test('old production frontend environment cannot redirect normal development', () => {
  const env = isolatedEnvironment({ VITE_API_BASE_URL: 'https://live.example/api', VITE_PROXY_TARGET: 'https://live.example' });
  assert.equal(env.VITE_API_BASE_URL, '/api/v1');
  assert.equal(env.VITE_PROXY_TARGET, 'http://127.0.0.1:8000');
});
for (const target of ['https://live.example', 'http://127.0.0.1.evil.example', 'http://user:pass@localhost', 'http://localhost/live?target=prod']) {
  test(`rejects an unsafe development target ${target}`, () => assert.throws(() => isolatedEnvironment({ CAMPUSHUB_DEV_API_URL: target })));
}
test('the isolated Docker API hostname is allowed', () => assert.equal(isolatedEnvironment({ CAMPUSHUB_DEV_API_URL: 'http://backend:8000' }).VITE_PROXY_TARGET, 'http://backend:8000'));

test('the normal npm command always starts isolated development', async () => {
  const { readFile } = await import('node:fs/promises');
  const pkg = JSON.parse(await readFile(new URL('../../package.json', import.meta.url), 'utf8'));
  assert.equal(pkg.scripts.dev, 'node scripts/dev-isolated.mjs');
  assert.equal(pkg.scripts['dev:local'], 'node scripts/dev-isolated.mjs');
});
