const { Readable } = require('node:stream');
const { pipeline } = require('node:stream/promises');

function makeProxy(env, fetchUpstream = fetch) {
  return async (req, res) => {
    const unavailable = (status, message) => {
      res.statusCode = status;
      res.setHeader('Content-Type', 'application/json');
      res.setHeader('Cache-Control', 'no-store');
      res.end(JSON.stringify({ error: { code: 'staging_unavailable', message } }));
    };
    const key = env.CAMPUSHUB_STAGING_ACCESS_KEY;
    let origin;
    try {
      origin = new URL(env.CAMPUSHUB_STAGING_API_ORIGIN);
      if (origin.protocol !== 'https:' || origin.username || origin.password || origin.pathname !== '/' || origin.search || origin.hash
          || ['ba-165bdea1075744ef9ae3c132c5ceeb38.ecs.ap-south-1.on.aws', 'campus-hub-orcin-nine.vercel.app'].includes(origin.hostname)
          || !key || key.length < 32) throw new Error('Invalid staging configuration');
    } catch {
      return unavailable(503, 'The preview data service is not available.');
    }
    const incoming = new URL(req.url, 'https://preview.invalid');
    const suffix = incoming.searchParams.get('__campushub_path') ?? incoming.pathname.replace(/^\/api\//, '');
    incoming.searchParams.delete('__campushub_path');
    const target = new URL('/api/' + suffix, origin);
    if (target.origin !== origin.origin || !target.pathname.startsWith('/api/')) return unavailable(400, 'Invalid API path.');
    target.search = incoming.search;
    const headers = new Headers();
    for (const name of ['authorization', 'content-type', 'accept', 'if-none-match']) {
      if (req.headers[name]) headers.set(name, req.headers[name]);
    }
    headers.set('x-campushub-staging-key', key);
    try {
      const upstream = await fetchUpstream(target, {
        method: req.method, headers, redirect: 'manual', signal: AbortSignal.timeout(30000),
        ...(!['GET', 'HEAD'].includes(req.method) ? { body: Readable.toWeb(req), duplex: 'half' } : {}),
      });
      res.statusCode = upstream.status;
      for (const name of ['content-type', 'content-disposition', 'retry-after', 'x-content-type-options']) {
        const value = upstream.headers.get(name);
        if (value) res.setHeader(name, value);
      }
      res.setHeader('Cache-Control', 'private, no-store');
      if (upstream.body && req.method !== 'HEAD') await pipeline(Readable.fromWeb(upstream.body), res);
      else res.end();
    } catch {
      if (!res.headersSent) unavailable(502, 'The preview data service could not be reached.');
      else res.destroy();
    }
  };
}

module.exports = makeProxy(process.env);
module.exports.makeProxy = makeProxy;
