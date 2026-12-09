import { createRequire } from 'node:module';
import { Readable, Writable } from 'node:stream';
import assert from 'node:assert/strict';
import test from 'node:test';
const { makeProxy } = createRequire(import.meta.url)('../staging-proxy.cjs');

function response() {
  const chunks = [];
  const res = new Writable({ write(chunk, encoding, callback) { chunks.push(Buffer.from(chunk)); callback(); } });
  res.headers = {};
  res.setHeader = (name, value) => { res.headers[name.toLowerCase()] = value; };
  res.body = () => Buffer.concat(chunks).toString();
  return res;
}

test('preview proxy adds only its server key, strips cookies, and preserves API query', async () => {
  const env = { CAMPUSHUB_STAGING_API_ORIGIN: 'https://stage.example', CAMPUSHUB_STAGING_ACCESS_KEY: 's'.repeat(64) };
  let seen;
  const proxy = makeProxy(env, async (url, options) => {
    seen = { url: url.href, options };
    return new Response('{"ok":true}', { headers: { 'content-type': 'application/json' } });
  });
  const req = Readable.from([]);
  Object.assign(req, { method: 'GET', url: '/stage-proxy?__campushub_path=v1/students&page=2',
    headers: { authorization: 'Bearer synthetic', cookie: 'private-cookie', 'x-campushub-staging-key': 'forged' } });
  const res = response();
  await proxy(req, res);
  assert.equal(seen.url, 'https://stage.example/api/v1/students?page=2');
  assert.equal(seen.options.headers.get('x-campushub-staging-key'), env.CAMPUSHUB_STAGING_ACCESS_KEY);
  assert.equal(seen.options.headers.get('cookie'), null);
  assert.equal(seen.options.redirect, 'manual');
  assert.equal(res.body(), '{"ok":true}');
  assert.ok(!res.body().includes(env.CAMPUSHUB_STAGING_ACCESS_KEY));
});

test('misconfigured preview cannot forward credentials to production or another origin', async () => {
  for (const origin of ['https://ba-165bdea1075744ef9ae3c132c5ceeb38.ecs.ap-south-1.on.aws', 'http://stage.example', 'https://user:pass@stage.example']) {
    let called = false;
    const req = Readable.from([]);
    Object.assign(req, { method: 'GET', url: '/api/v1/students', headers: {} });
    const res = response();
    await makeProxy({ CAMPUSHUB_STAGING_API_ORIGIN: origin, CAMPUSHUB_STAGING_ACCESS_KEY: 's'.repeat(64) }, () => { called = true; })(req, res);
    assert.equal(called, false);
    assert.equal(res.statusCode, 503);
  }
});

test('path traversal cannot leave the staging API prefix', async () => {
  const req = Readable.from([]);
  Object.assign(req, { method: 'GET', url: '/stage-proxy?__campushub_path=..%2Fhealth', headers: {} });
  const res = response();
  let called = false;
  await makeProxy({ CAMPUSHUB_STAGING_API_ORIGIN: 'https://stage.example', CAMPUSHUB_STAGING_ACCESS_KEY: 's'.repeat(64) }, () => { called = true; })(req, res);
  assert.equal(called, false);
  assert.equal(res.statusCode, 400);
});
