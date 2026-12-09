"""Small scheduled availability/backup monitor; logs aggregate status only."""
from __future__ import annotations
import datetime as dt
import json
import os
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def available(url, expected):
    try:
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(urllib.request.Request(url, headers={'User-Agent':'CampusHub-Availability/1'}), timeout=8) as response:
            body = response.read(4096)
            return response.status == 200 and expected in body
    except Exception:
        return False


def backup_age_hours(snapshots, now):
    ready = [s for s in snapshots if s['Status'] == 'available' and s.get('SnapshotCreateTime')]
    if not ready:
        return 100000
    return max(0, (now-max(s['SnapshotCreateTime'] for s in ready)).total_seconds()/3600)


def expired_owned_snapshots(snapshots, now, retention_days):
    # Preserve the newest available snapshot even if a schedule has stopped.
    ready = [s for s in snapshots if s['Status'] == 'available' and s.get('SnapshotCreateTime')]
    newest = max(ready, key=lambda s:s['SnapshotCreateTime'])['DBSnapshotIdentifier'] if ready else None
    return [s for s in ready if s['DBSnapshotIdentifier'] != newest
            and s['DBSnapshotIdentifier'].startswith('campushub-scheduled-')
            and s['SnapshotCreateTime'] < now-dt.timedelta(days=retention_days)]


def handler(event, context):
    import boto3
    from botocore.config import Config
    config = Config(connect_timeout=3, read_timeout=8, retries={'mode':'standard','total_max_attempts':2})
    rds = boto3.client('rds', config=config)
    cloudwatch = boto3.client('cloudwatch', config=config)
    now = dt.datetime.now(dt.timezone.utc)
    database = os.environ['DATABASE_IDENTIFIER']
    snapshots = []
    for page in rds.get_paginator('describe_db_snapshots').paginate(DBInstanceIdentifier=database):
        snapshots.extend(page['DBSnapshots'])
    if event.get('backup') is True:
        identifier = 'campushub-scheduled-'+now.strftime('%Y-%m-%d')
        if not any(s['DBSnapshotIdentifier'] == identifier for s in snapshots):
            rds.create_db_snapshot(DBInstanceIdentifier=database, DBSnapshotIdentifier=identifier,
                Tags=[{'Key':'Application','Value':'CampusHub'},{'Key':'Purpose','Value':'scheduled-backup'}])
        for snapshot in expired_owned_snapshots(snapshots, now, int(os.environ.get('RETENTION_DAYS','7'))):
            if snapshot['DBInstanceIdentifier'] != database:
                continue
            tags = rds.list_tags_for_resource(ResourceName=snapshot['DBSnapshotArn'])['TagList']
            if {'Key':'Purpose','Value':'scheduled-backup'} in tags:
                rds.delete_db_snapshot(DBSnapshotIdentifier=snapshot['DBSnapshotIdentifier'])
    backend = available(os.environ['BACKEND_PROBE_URL'], b'"status"')
    frontend = available(os.environ['FRONTEND_PROBE_URL'], b'CampusHub')
    age = backup_age_hours(snapshots, now)
    cloudwatch.put_metric_data(Namespace='CampusHub/Operations', MetricData=[
        {'MetricName':'Availability','Dimensions':[{'Name':'Target','Value':'Backend'}], 'Value':int(backend),'Unit':'Count'},
        {'MetricName':'Availability','Dimensions':[{'Name':'Target','Value':'Frontend'}], 'Value':int(frontend),'Unit':'Count'},
        {'MetricName':'BackupAgeHours','Value':age,'Unit':'None'},
        {'MetricName':'MonitorHeartbeat','Value':1,'Unit':'Count'},
    ])
    result = {'backend_available':backend,'frontend_available':frontend,'backup_age_hours':round(age,2)}
    print(json.dumps(result))
    return result
