"""Version-aware S3 antivirus worker. Only this role can write scan tags."""
from __future__ import annotations
import json
import os
import socket
import struct
from urllib.parse import unquote_plus

MAX_BYTES = 15 * 1024 * 1024
TAG = 'CampusHubMalwareScanStatus'


def scan(data):
    with socket.create_connection((os.environ['CLAMAV_HOST'],3310),timeout=20) as stream:
        stream.settimeout(20)
        stream.sendall(b'zINSTREAM\0')
        for offset in range(0,len(data),65536):
            block = data[offset:offset+65536]
            stream.sendall(struct.pack('!I',len(block))+block)
        stream.sendall(b'\0\0\0\0')
        response = bytearray()
        while len(response) < 4096:
            block = stream.recv(1024)
            if not block:
                break
            response.extend(block)
            if b'\0' in block:
                break
    answer = bytes(response).rstrip(b'\0\r\n')
    if answer == b'stream: OK':
        return 'NO_THREATS_FOUND'
    if answer.endswith(b' FOUND'):
        return 'THREATS_FOUND'
    raise RuntimeError('The antivirus service did not return a trusted result.')


def process(s3, record, allowed_bucket):
    bucket = record['s3']['bucket']['name']
    if bucket != allowed_bucket:
        raise ValueError('Bucket is outside the scanner scope.')
    key = unquote_plus(record['s3']['object']['key'])
    version = record['s3']['object'].get('versionId')
    parameters = {'Bucket':bucket,'Key':key}
    if version:
        parameters['VersionId'] = version
    response = s3.get_object(**parameters)
    # A manual rescan may omit VersionId. Bind its verdict to the version that
    # was actually read, even if another version arrives during scanning.
    if not version and response.get('VersionId'):
        parameters['VersionId'] = response['VersionId']
    if not parameters.get('VersionId'):
        response['Body'].close()
        raise RuntimeError('Versioned objects are required for a trusted scan result.')
    try:
        data = response['Body'].read(MAX_BYTES+1)
    finally:
        response['Body'].close()
    if len(data) > MAX_BYTES:
        status = 'UNSUPPORTED'
    else:
        status = scan(data)
    # Preserve unrelated application/operator tags on the exact scanned version.
    tags = s3.get_object_tagging(**parameters).get('TagSet',[])
    tags = [tag for tag in tags if tag['Key'] != TAG]
    if len(tags) >= 10:
        raise RuntimeError('No safe tag slot is available for the scan result.')
    s3.put_object_tagging(**parameters, Tagging={'TagSet':tags+[{'Key':TAG,'Value':status}]})
    return status


def handler(event, context):
    import boto3
    from botocore.config import Config
    s3 = boto3.client('s3',config=Config(connect_timeout=3,read_timeout=10,
        retries={'mode':'standard','total_max_attempts':2}))
    records = event.get('Records',[])
    if not isinstance(records,list) or not 1 <= len(records) <= 10:
        raise ValueError('A bounded S3 scan event is required.')
    totals = {}
    if all(record.get('eventSource') == 'aws:sqs' for record in records):
        failures = []
        for message in records:
            try:
                payload = json.loads(message['body'])
                # S3 sends a test notification when the queue is attached.
                if payload.get('Event') == 's3:TestEvent':
                    continue
                nested = payload.get('Records',[])
                if not isinstance(nested,list) or not 1 <= len(nested) <= 10:
                    raise ValueError('Invalid bounded S3 scan message.')
                for record in nested:
                    status = process(s3,record,os.environ['DOCUMENTS_BUCKET'])
                    totals[status] = totals.get(status,0)+1
            except Exception:
                failures.append({'itemIdentifier':message['messageId']})
        print(json.dumps({'scan_results':totals,'failed_messages':len(failures)}))
        return {'batchItemFailures':failures}
    try:
        for record in records:
            status = process(s3,record,os.environ['DOCUMENTS_BUCKET'])
            totals[status] = totals.get(status,0)+1
    except Exception:
        # No clean tag is written on errors. Lambda retries, then sends to DLQ.
        print(json.dumps({'scan_batch_failed':True,'completed':sum(totals.values())}))
        raise RuntimeError('Document scanning failed; retry required.') from None
    print(json.dumps({'scan_results':totals}))
    return totals
