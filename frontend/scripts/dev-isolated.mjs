import { spawn } from 'node:child_process';
import { pathToFileURL } from 'node:url';

export function isolatedEnvironment(env = process.env) {
  const url = new URL(env.CAMPUSHUB_DEV_API_URL || 'http://127.0.0.1:8000');
  if (url.protocol !== 'http:' || !['127.0.0.1', 'localhost', '[::1]', 'backend'].includes(url.hostname)
      || url.username || url.password || url.pathname !== '/' || url.search || url.hash) {
    throw new Error('Development must use an isolated local API. Open the live website for live data.');
  }
  return { ...env, VITE_API_BASE_URL: '/api/v1', VITE_PROXY_TARGET: url.origin };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const env = isolatedEnvironment();
  console.log(`CampusHub development API: ${env.VITE_PROXY_TARGET} (isolated from live data)`);
  const child = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', ...process.argv.slice(2)], { stdio: 'inherit', env });
  for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child.kill(signal));
  child.on('exit', code => process.exit(code ?? 1));
}
