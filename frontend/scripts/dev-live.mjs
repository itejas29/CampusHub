// Runs the local frontend against the live API. No database credentials are used.
import { spawn } from "node:child_process";
const child = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "--host", ...process.argv.slice(2)], {
  stdio: "inherit",
  env: { ...process.env, VITE_API_BASE_URL: "/api/v1", VITE_PROXY_TARGET: "https://ba-165bdea1075744ef9ae3c132c5ceeb38.ecs.ap-south-1.on.aws" },
});
child.on("exit", code => process.exit(code ?? 1));
