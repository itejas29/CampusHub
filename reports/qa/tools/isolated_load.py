"""Controlled local load test; refuses every target except our isolated stack.

Run with the backend's Python environment. Results contain aggregate metrics
only. This measures local capacity and is not an AWS capacity certification.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import subprocess
import time
from urllib.parse import urlsplit

import httpx


def target_port(description: dict) -> int:
    env = dict(v.split('=', 1) for v in description['Config']['Env'] if '=' in v)
    db = urlsplit(env.get('DATABASE_URL', '').replace('postgresql+psycopg:', 'postgresql:'))
    project = description['Config']['Labels'].get('com.docker.compose.project', '')
    if (project not in ('campushub-dev', 'campushub-stage')
            or env.get('ENVIRONMENT') not in ('development', 'staging')
            or env.get('AWS_DATABASE_SECRET_ARN') or env.get('STORAGE_BACKEND') != 'local'
            or env.get('CAMPUSHUB_SEED_SYNTHETIC') != '1'
            or db.hostname != 'postgres' or db.path not in ('/campushub_dev', '/campushub_stage')):
        raise ValueError('Refusing load outside the isolated synthetic development/staging stack.')
    bindings = description['NetworkSettings']['Ports'].get('8000/tcp') or []
    if len(bindings) != 1 or bindings[0]['HostIp'] != '127.0.0.1':
        raise ValueError('An exclusive loopback-only API binding is required.')
    return int(bindings[0]['HostPort'])


def percentile(values, fraction):
    ordered = sorted(values)
    return round(ordered[min(len(ordered)-1, int((len(ordered)-1)*fraction))], 2) if ordered else None


async def run(args):
    info = json.loads(subprocess.check_output(['docker', 'inspect', args.container]))[0]
    port = target_port(info)
    command = '''import json
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models.identity import Student, User
with SessionLocal() as db:
 rows = db.scalars(select(User.email).join(Student,Student.user_id==User.id).where(User.is_active.is_(True),User.email.like('%@campushub.example.com')).order_by(User.id).limit(100)).all()
 print(json.dumps(rows))
'''
    emails = json.loads(subprocess.check_output(['docker', 'exec', args.container, 'python', '-c', command]))
    if len(emails) < args.users or any(not email.endswith('@campushub.example.com') for email in emails):
        raise ValueError('Not enough verified synthetic accounts for distinct virtual users.')
    base = f'http://127.0.0.1:{port}'
    latencies, codes = defaultdict(list), defaultdict(Counter)
    in_flight = maximum_in_flight = active_users = maximum_users = 0
    resources = []
    async with httpx.AsyncClient(base_url=base, timeout=15, follow_redirects=False,
                                 limits=httpx.Limits(max_connections=args.users+5)) as client:
        async def request(label, method, path, **kwargs):
            nonlocal in_flight, maximum_in_flight
            begin = time.perf_counter()
            in_flight += 1
            maximum_in_flight = max(maximum_in_flight, in_flight)
            try:
                result = await client.request(method, path, **kwargs)
                codes[label][str(result.status_code)] += 1
                return result
            except httpx.HTTPError:
                codes[label]['network_error'] += 1
                return None
            finally:
                latencies[label].append((time.perf_counter()-begin)*1000)
                in_flight -= 1

        # Login is measured separately from browsing, using distinct accounts.
        headers = []
        for email in emails[:args.users]:
            response = await request('login', 'POST', '/api/v1/auth/login',
                                     json={'email': email, 'password': 'Campus@123'})
            if response is None or response.status_code != 200:
                raise RuntimeError('Synthetic login failed; refusing a misleading browsing result.')
            headers.append({'Authorization': 'Bearer '+response.json()['tokens']['access_token']})
        start = time.monotonic()
        finish = start + args.duration + args.ramp

        async def virtual_user(index):
            nonlocal active_users, maximum_users
            await asyncio.sleep(args.ramp * index / args.users)
            active_users += 1
            maximum_users = max(maximum_users, active_users)
            rng = random.Random(index)
            choices = [('dashboard', '/dashboard/student'), ('notifications', '/notifications'),
                       ('internships', '/internships/enrollments/me'), ('announcements', '/announcements')]
            if args.database_heavy:
                choices = [('dashboard', '/dashboard/student'), ('internships', '/internships/enrollments/me')]
            try:
                while time.monotonic() < finish:
                    if rng.random() < .08:
                        await request('mark_notifications_read', 'POST', '/api/v1/notifications/read',
                                      headers=headers[index], json={'all': True})
                    else:
                        label, path = rng.choice(choices)
                        await request(label, 'GET', '/api/v1'+path, headers=headers[index])
                    await asyncio.sleep(args.think)
            finally:
                active_users -= 1

        async def sample_resources():
            while time.monotonic() < finish:
                process = await asyncio.create_subprocess_exec('docker', 'stats', '--no-stream', '--format',
                    '{{json .}}', args.container, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
                data, _ = await process.communicate()
                try:
                    row = json.loads(data)
                    resources.append({'elapsed_s': round(time.monotonic()-start, 1),
                                      'cpu': row['CPUPerc'], 'memory': row['MemUsage']})
                except (ValueError, KeyError):
                    resources.append({'elapsed_s': round(time.monotonic()-start, 1), 'sample': 'unavailable'})
                await asyncio.sleep(2)

        await asyncio.gather(*(virtual_user(i) for i in range(args.users)), sample_resources())
        elapsed = time.monotonic()-start
        # Recovery is measured with a fresh request after all concurrent users exit.
        await request('recovery_readiness', 'GET', '/ready')
        await request('recovery_dashboard', 'GET', '/api/v1/dashboard/student', headers=headers[0])
    result = {'environment': 'local-isolated-postgres18', 'users': args.users,
              'maximum_active_users': maximum_users, 'maximum_in_flight_requests': maximum_in_flight,
              'elapsed_s': round(elapsed, 2), 'ramp_s': args.ramp,
              'think_s': args.think, 'database_heavy': args.database_heavy,
              'requests_per_s': round(sum(len(v) for k,v in latencies.items() if k not in ('login','recovery_readiness','recovery_dashboard'))/elapsed, 2),
              'endpoints': {label: {'count': len(values), 'p50_ms': percentile(values,.50),
                    'p95_ms': percentile(values,.95), 'p99_ms': percentile(values,.99),
                    'statuses': dict(codes[label])} for label,values in latencies.items()},
              'resources': resources}
    Path(args.out).write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'resources'}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container', choices=['campushub-dev-backend-1','campushub-stage-backend-1'], default='campushub-dev-backend-1')
    parser.add_argument('--users', type=int, choices=range(1,51), default=10)
    parser.add_argument('--duration', type=int, choices=range(5,121), default=30)
    parser.add_argument('--ramp', type=float, default=5)
    parser.add_argument('--think', type=float, default=.5)
    parser.add_argument('--database-heavy', action='store_true')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    if not 0 <= args.ramp <= 30 or not .1 <= args.think <= 10:
        parser.error('Use a ramp between 0 and 30 seconds and think time between 0.1 and 10 seconds.')
    asyncio.run(run(args))


if __name__ == '__main__':
    main()
