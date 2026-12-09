import { spawnSync } from 'node:child_process';
import { buildOutput } from './build-output.mjs';
const env = { ...process.env, VITE_API_BASE_URL: '/api/v1' };
for (const command of [['node_modules/typescript/bin/tsc', '-b'], ['node_modules/vite/bin/vite.js', 'build']]) {
  const result = spawnSync(process.execPath, command, { stdio: 'inherit', env });
  if (result.status !== 0) process.exit(result.status ?? 1);
}
await buildOutput(process.cwd(), env);
