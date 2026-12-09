"""Bounded AWS staging check. Never accepts a production or arbitrary target."""
import argparse
import asyncio
from collections import Counter, defaultdict
import datetime as dt
import json
from pathlib import Path
import random
import time

import httpx
from isolated_load import percentile

# Updated only after provisioning and reviewing this isolated service.
STAGING_ORIGIN='https://st-76e4bbeb8a7c4711bc9776908aa8febd.ecs.ap-south-1.on.aws'


async def run(args):
    key=Path(args.key_file).read_text().strip()
    if len(key)<32:
        raise ValueError('The private staging key is required.')
    samples=defaultdict(list)
    statuses=defaultdict(Counter)
    active=maximum=active_users=maximum_users=0
    async with httpx.AsyncClient(base_url=STAGING_ORIGIN,headers={'x-campushub-staging-key':key},
            timeout=30,follow_redirects=False,limits=httpx.Limits(max_connections=args.users+5)) as client:
        health=await client.get('/health')
        health.raise_for_status()
        if health.json().get('environment')!='staging':
            raise ValueError('Refusing a service outside staging.')
        configuration=await client.get('/api/v1/auth/config')
        configuration.raise_for_status()
        if configuration.json().get('demo_mode') is not True:
            raise ValueError('Synthetic staging mode is required.')
        admin=await client.post('/api/v1/auth/login',json={'email':'admin@campushub.example.com','password':'Campus@123'})
        admin.raise_for_status()
        directory=await client.get('/api/v1/students?page_size=100',headers={'Authorization':'Bearer '+admin.json()['tokens']['access_token']})
        directory.raise_for_status()
        emails=[row['email'] for row in directory.json()['items']]
        if len(set(emails))<args.users or any(not e.endswith('@campushub.example.com') for e in emails):
            raise ValueError('Refusing a directory that is not the synthetic staging cohort.')

        async def request(label,method,path,headers=None,**kwargs):
            nonlocal active,maximum
            active+=1
            maximum=max(maximum,active)
            begin=time.perf_counter()
            try:
                result=await client.request(method,path,headers=headers,**kwargs)
                statuses[label][str(result.status_code)]+=1
                return result
            except httpx.HTTPError:
                statuses[label]['network_error']+=1
                return None
            finally:
                samples[label].append((time.perf_counter()-begin)*1000)
                active-=1
        tokens=[]
        for email in emails[:args.users]:
            login=await request('login','POST','/api/v1/auth/login',json={'email':email,'password':'Campus@123'})
            if login is None or login.status_code!=200:
                raise RuntimeError('Synthetic login failed before browsing; refusing misleading results.')
            tokens.append({'Authorization':'Bearer '+login.json()['tokens']['access_token']})
        start_utc=dt.datetime.now(dt.timezone.utc).isoformat()
        started=time.monotonic()
        finish=started+args.duration+args.ramp
        async def user(index):
            nonlocal active_users,maximum_users
            await asyncio.sleep(args.ramp*index/args.users)
            active_users+=1
            maximum_users=max(maximum_users,active_users)
            rng=random.Random(index)
            try:
                while time.monotonic()<finish:
                    if rng.random()<.08:
                        await request('notification_write','POST','/api/v1/notifications/read',tokens[index],json={'all':True})
                    else:
                        label,path=rng.choice([('dashboard','/dashboard/student'),('internships','/internships/enrollments/me'),
                                              ('notifications','/notifications'),('announcements','/announcements')])
                        await request(label,'GET','/api/v1'+path,tokens[index])
                    await asyncio.sleep(args.think)
            finally:
                active_users-=1
        await asyncio.gather(*(user(i) for i in range(args.users)))
        elapsed=time.monotonic()-started
        await request('recovery_readiness','GET','/ready')
        await request('recovery_dashboard','GET','/api/v1/dashboard/student',tokens[0])
    result={'environment':'isolated-AWS-staging-synthetic-SQLite','users':args.users,
        'start_utc':start_utc,'end_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'elapsed_s':round(elapsed,2),'maximum_active_users':maximum_users,'maximum_in_flight_requests':maximum,
        'think_s':args.think,'ramp_s':args.ramp,
        'endpoints':{name:{'count':len(rows),'p50_ms':percentile(rows,.5),'p95_ms':percentile(rows,.95),
            'p99_ms':percentile(rows,.99),'statuses':dict(statuses[name])} for name,rows in samples.items()},
        'capacity_scope':'Quarter-vCPU synthetic staging only; not a production PostgreSQL capacity guarantee.'}
    Path(args.out).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--key-file',required=True)
    parser.add_argument('--out',required=True)
    parser.add_argument('--users',type=int,choices=range(1,51),default=10)
    parser.add_argument('--duration',type=int,choices=range(5,61),default=20)
    parser.add_argument('--ramp',type=float,default=3)
    parser.add_argument('--think',type=float,default=1)
    args=parser.parse_args()
    if not 0<=args.ramp<=10 or not .5<=args.think<=5:
        parser.error('Use a ramp of 0–10 seconds and think time of 0.5–5 seconds.')
    asyncio.run(run(args))
