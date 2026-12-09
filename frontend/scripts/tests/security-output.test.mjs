import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { apiOrigin, headersFor, LIVE_API, secureHtml } from '../build-output.mjs';

test('preview never falls back to the production database API', () => {
  assert.equal(apiOrigin({ VERCEL: '1', VERCEL_ENV: 'preview' }), null);
  assert.throws(() => apiOrigin({ VERCEL_ENV: 'preview', CAMPUSHUB_STAGING_API_ORIGIN: LIVE_API }));
  assert.equal(apiOrigin({ VERCEL_ENV: 'preview', CAMPUSHUB_STAGING_API_ORIGIN: 'https://staging.example.test' }), 'https://staging.example.test');
});
test('enforced script policy has no broad host or inline execution permission', () => {
  const h = headersFor(['sha256-abc']);
  assert.ok(h['Content-Security-Policy']);
  assert.ok(!h['Content-Security-Policy-Report-Only']);
  assert.match(h['Content-Security-Policy'], /script-src 'sha256-abc' 'strict-dynamic'/);
  assert.match(h['Content-Security-Policy'], /connect-src 'self'/);
  assert.match(h['Content-Security-Policy'], /object-src 'none'/);
});
test('hashed loader and SRI are regenerated for the exact built bytes', async () => {
  const dir = await mkdtemp(path.join(os.tmpdir(), 'campushub-csp-'));
  try {
    await mkdir(path.join(dir, 'assets'));
    await writeFile(path.join(dir, 'assets', 'app.js'), 'console.log(1)');
    const html = '<script type="module" src="/assets/app.js"></script>';
    const before = await secureHtml(html, path.join(dir, 'assets'));
    await writeFile(path.join(dir, 'assets', 'app.js'), 'console.log(2)');
    const after = await secureHtml(html, path.join(dir, 'assets'));
    assert.notEqual(before.headers['Content-Security-Policy'], after.headers['Content-Security-Policy']);
    assert.match(after.html, /s\.integrity="sha256-/);
    assert.match(after.html, /if\(value!==entry\)throw/);
    await assert.rejects(secureHtml('<script>alert(1)</script>', path.join(dir, 'assets')));
    await assert.rejects(secureHtml('<script src="/api/user-upload.js"></script>', path.join(dir, 'assets')));
  } finally { await rm(dir, { recursive: true, force: true }); }
});
