"""Sample the load-test API's CPU and memory until --seconds have passed.

    python proc_sampler.py --container campushub_loadapi --seconds 90 --out run.cpu.json
    python proc_sampler.py --port 8201 --seconds 90 --out run.cpu.json

loadtest.py samples the server with `ps`, which Windows does not have, and
which cannot see into a container. This records CPU % (of one core, as `ps`
reports it) and memory — from `docker stats` for a container, or from the
process listening on --port.
"""
import argparse, json, subprocess, time

ap = argparse.ArgumentParser()
ap.add_argument("--container")
ap.add_argument("--port", type=int, default=8201)
ap.add_argument("--seconds", type=float, required=True)
ap.add_argument("--out", required=True)
args = ap.parse_args()


def _mb(text: str) -> float:
    value = text.strip().split("/")[0].strip()
    for unit, factor in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 2**20)):
        if value.endswith(unit):
            return round(float(value[: -len(unit)]) * factor, 1)
    return 0.0


if args.container:
    def sample():
        out = subprocess.run(["docker", "stats", args.container, "--no-stream", "--format",
                              "{{.CPUPerc}}|{{.MemUsage}}"], capture_output=True, text=True).stdout
        cpu, mem = out.strip().split("|")
        return float(cpu.rstrip("%")), _mb(mem)
else:
    import psutil

    pid = next(c.pid for c in psutil.net_connections("tcp")
               if c.laddr and c.laddr.port == args.port and c.status == psutil.CONN_LISTEN)
    proc = psutil.Process(pid)
    proc.cpu_percent(None)

    def sample():
        time.sleep(1)
        return proc.cpu_percent(None), round(proc.memory_info().rss / 2**20, 1)

samples, end = [], time.time() + args.seconds
while time.time() < end:
    cpu, mem = sample()
    samples.append({"t": round(time.time(), 1), "cpu_pct": cpu, "rss_mb": mem})
json.dump({"source": args.container or f"port {args.port}",
           "cpu_pct_max": max(s["cpu_pct"] for s in samples),
           "rss_mb_max": max(s["rss_mb"] for s in samples), "samples": samples},
          open(args.out, "w"), indent=1)
print(f"cpu_max={max(s['cpu_pct'] for s in samples)}% rss_max={max(s['rss_mb'] for s in samples)}MB")
