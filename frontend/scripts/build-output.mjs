import { createHash } from 'node:crypto';
import { cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

export const LIVE_API = 'https://ba-165bdea1075744ef9ae3c132c5ceeb38.ecs.ap-south-1.on.aws';
export const LIVE_SITE = 'https://campus-hub-orcin-nine.vercel.app';

export function apiOrigin(env) {
  if (env.VERCEL_ENV === 'production') return LIVE_API;
  if (!env.VERCEL && !env.VERCEL_ENV) return 'http://127.0.0.1:8000';
  if (!env.CAMPUSHUB_STAGING_API_ORIGIN) return null;
  const u = new URL(env.CAMPUSHUB_STAGING_API_ORIGIN);
  if (u.protocol !== 'https:' || u.username || u.password || u.pathname !== '/' || u.search || u.hash
      || [new URL(LIVE_API).hostname, new URL(LIVE_SITE).hostname].includes(u.hostname)) {
    throw new Error('Preview deployments require a separate staging API origin.');
  }
  return u.origin;
}

export function headersFor(hashes) {
  if (!hashes.length) throw new Error('No trusted entry scripts were found.');
  const policy = ["default-src 'none'", `script-src ${[...new Set(hashes)].map(h => `'${h}'`).join(' ')} 'strict-dynamic' 'report-sample'`,
    "style-src 'self' 'unsafe-inline'", "font-src 'self'", "img-src 'self' data: blob:",
    "connect-src 'self'", "frame-src 'self' blob:", "object-src 'none'", "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'",
    "require-trusted-types-for 'script'", "trusted-types campushub-entry", 'report-uri /api/v1/security/csp-report', 'report-to csp'].join('; ');
  if (Buffer.byteLength(policy) > 12000) throw new Error('CSP is too large; review entry-script generation.');
  return {
    'Content-Security-Policy': policy,
    'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
    'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
    'Cross-Origin-Opener-Policy': 'same-origin-allow-popups',
    'Cross-Origin-Resource-Policy': 'same-origin',
  };
}

export async function secureHtml(html, assetsDirectory) {
  const scripts = [...html.matchAll(/<script\b[^>]*>[\s\S]*?<\/script>/gi)];
  if (scripts.length !== 1) throw new Error('Expected exactly one trusted build entry script.');
  const [tag] = scripts[0];
  const entry = /\bsrc="(\/assets\/[\w.-]+\.js)"/.exec(tag)?.[1];
  if (!entry || /\bintegrity=/.test(tag)) throw new Error('Untrusted or inline entry script in build.');
  if (/rel="modulepreload"/.test(html)) throw new Error('Parser-inserted module preloads are incompatible with this strict CSP.');
  const bytes = await readFile(path.join(assetsDirectory, path.basename(entry)));
  const entryDigest = createHash('sha256').update(bytes).digest('base64');
  // The sole inline script is generated from a validated immutable entry URL.
  // A non-parser-inserted module tag lets strict-dynamic cover its imports.
  // The only Trusted Types policy accepts that one entry URL, never user input.
  const loader = `(()=>{const entry=${JSON.stringify(entry)};const s=document.createElement("script");s.type="module";const p=globalThis.trustedTypes?.createPolicy("campushub-entry",{createScriptURL(value){if(value!==entry)throw new TypeError("Untrusted script URL");return entry;}});s.integrity="sha256-${entryDigest}";s.crossOrigin="anonymous";s.src=p?p.createScriptURL(entry):entry;document.head.append(s);})();`;

  const hash = `sha256-${createHash('sha256').update(loader).digest('base64')}`;
  return { html: html.replace(tag, `<script>${loader}</script>`), headers: headersFor([hash]) };
}

export async function buildOutput(root, env = process.env) {
  const dist = path.join(root, 'dist');
  const output = path.join(root, '.vercel', 'output');
  const secured = await secureHtml(await readFile(path.join(dist, 'index.html'), 'utf8'), path.join(dist, 'assets'));
  await writeFile(path.join(dist, 'index.html'), secured.html);
  await rm(output, { recursive: true, force: true });
  await mkdir(output, { recursive: true });
  await cp(dist, path.join(output, 'static'), { recursive: true });
  const licenses = path.join(output, 'static', 'licenses', 'fonts');
  await mkdir(licenses, { recursive: true });
  for (const font of ['lexend', 'source-sans-3', 'jetbrains-mono']) await cp(path.join(root, 'node_modules', '@fontsource-variable', font, 'LICENSE'), path.join(licenses, `${font}.txt`));
  const target = apiOrigin(env);
  const preview = !!(env.VERCEL || env.VERCEL_ENV) && env.VERCEL_ENV !== 'production';
  if (preview && target) {
    const directory = path.join(output, 'functions', 'stage-proxy.func');
    await mkdir(directory, { recursive: true });
    await cp(path.join(root, 'scripts', 'staging-proxy.cjs'), path.join(directory, 'index.js'));
    await writeFile(path.join(directory, '.vc-config.json'), JSON.stringify({ runtime: 'nodejs24.x', handler: 'index.js', launcherType: 'Nodejs' }));
  }
  await writeFile(path.join(output, 'static', 'preview-api-unavailable.json'), JSON.stringify({ error: { code: 'preview_unavailable', message: 'The preview data service is not available.' } }));
  const reportOrigin = env.VERCEL_ENV === 'production' ? LIVE_SITE : (env.VERCEL_URL ? `https://${env.VERCEL_URL}` : 'http://127.0.0.1:5182');
  const headers = { ...secured.headers, 'Reporting-Endpoints': `csp="${reportOrigin}/api/v1/security/csp-report"` };
  const routes = [
    { src: '/(.*)', headers, continue: true },
    target ? { src: '/api/(.*)', dest: preview ? '/stage-proxy?__campushub_path=$1' : `${target}/api/$1` }
      : { src: '/api/(.*)', dest: '/preview-api-unavailable.json', status: 503, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } },
    { src: '/assets/(.*)', headers: { 'Cache-Control': 'public, max-age=31536000, immutable' }, continue: true },
    { handle: 'filesystem' },
    { src: '/assets/(.*)', status: 404 },
    { src: '/(.*)', dest: '/index.html', headers: { 'Cache-Control': 'no-cache' } },
  ];
  await writeFile(path.join(output, 'config.json'), JSON.stringify({ version: 3, routes }, null, 2));
  await writeFile(path.join(root, '.generated-security-headers.json'), JSON.stringify(headers, null, 2));
  console.log('Built static output with enforced, build-specific CSP; preview API is isolated.');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await buildOutput(process.cwd());
