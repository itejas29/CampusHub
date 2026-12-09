// Local production-bundle verifier: always uses an isolated loopback API.
import http from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import path from 'node:path';
import { isolatedEnvironment } from './dev-isolated.mjs';
const root = path.resolve('.vercel/output/static');
const config = JSON.parse(await readFile('.vercel/output/config.json', 'utf8'));
const target = new URL(isolatedEnvironment({ CAMPUSHUB_DEV_API_URL: process.env.CAMPUSHUB_SECURE_PREVIEW_API }).VITE_PROXY_TARGET);
const port = Number(process.env.CAMPUSHUB_PREVIEW_PORT || 5182);
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Invalid preview port');
const types = { '.html': 'text/html; charset=utf-8', '.js': 'application/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
http.createServer(async (req, res) => {
  for (const [key, value] of Object.entries(config.routes[0].headers)) res.setHeader(key, value);
  res.setHeader('Reporting-Endpoints', `csp="http://127.0.0.1:${port}/api/v1/security/csp-report"`);
  if (req.url?.startsWith('/api/')) {
    const upstream = http.request(new URL(req.url, target), { method: req.method, headers: { ...req.headers, host: target.host } }, reply => {
      res.writeHead(reply.statusCode || 502, reply.headers); reply.pipe(res);
    });
    upstream.on('error', () => { res.writeHead(502, { 'Content-Type': 'application/json' }); res.end('{"error":{"message":"Local test API is unavailable."}}'); });
    req.pipe(upstream); return;
  }
  try {
    let pathname = decodeURIComponent(new URL(req.url || '/', 'http://local').pathname);
    let filename = path.resolve(root, '.' + pathname);
    if (!filename.startsWith(root + path.sep) && filename !== root) throw new Error('path');
    let exists = false;
    try { exists = (await stat(filename)).isFile(); } catch { /* SPA route. */ }
    if (!exists && pathname.startsWith('/assets/')) { res.writeHead(404); res.end(); return; }
    if (!exists) filename = path.join(root, 'index.html');
    res.setHeader('Content-Type', types[path.extname(filename)] || 'application/octet-stream');
    res.setHeader('Cache-Control', 'no-store'); res.end(await readFile(filename));
  } catch { res.writeHead(400); res.end(); }
}).listen(port, '127.0.0.1', () => console.log(`Secure preview: http://127.0.0.1:${port}; isolated API ${target.origin}`));
