"""Generate the isolated ClamAV/S3 worker stack; contains no live credentials."""
import json
from pathlib import Path

R = lambda name: {'Ref':name}
S = lambda value: {'Fn::Sub':value}
A = lambda name, attribute: {'Fn::GetAtt':[name,attribute]}


def build():
    template = {'AWSTemplateFormatVersion':'2010-09-09',
        'Description':'Private CampusHub antivirus service and independent version-aware S3 scan worker. No application or database credentials.',
        'Metadata':{'AWSToolsMetrics':{'AWSAgentToolkit':'aws-cloudformation@3'}},
        'Parameters':{
            'VpcId':{'Type':'AWS::EC2::VPC::Id'},
            'Subnets':{'Type':'List<AWS::EC2::Subnet::Id>'},
            'RouteTableId':{'Type':'String','AllowedPattern':'rtb-[a-f0-9]+'},
            'Cluster':{'Type':'String'},
            'ExecutionRoleArn':{'Type':'String'},
            'DocumentsBucket':{'Type':'String','AllowedPattern':'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]'},
            'AlertsTopicArn':{'Type':'String'},
        },'Resources':{},'Outputs':{}}
    resources = template['Resources']
    def add(name, kind, properties, why, must, **other):
        resources[name] = {'Type':kind,'Metadata':{'com.aws.cloudformation.Context':{'why':why,'must':must}},
                           'Properties':properties,**other}
    for name, suffix in [('ScannerLogs','clamav'),('WorkerLogs','worker')]:
        add(name,'AWS::Logs::LogGroup',{'LogGroupName':S('/campushub/${AWS::StackName}/'+suffix),'RetentionInDays':14},
            'Bounded scanner diagnostics','Never log document bytes, object keys or personal records.',
            DeletionPolicy='RetainExceptOnCreate',UpdateReplacePolicy='Retain')
    add('ScannerGroup','AWS::EC2::SecurityGroup',{'GroupDescription':'Private antivirus daemon; no public ingress','VpcId':R('VpcId'),
        'SecurityGroupEgress':[{'IpProtocol':'tcp','FromPort':443,'ToPort':443,'CidrIp':'0.0.0.0/0'},
                              {'IpProtocol':'tcp','FromPort':80,'ToPort':80,'CidrIp':'0.0.0.0/0'}]},
        'Isolate untrusted scanning from the application and database',['Ingress only from the scan worker; outbound HTTP(S) downloads signatures.'])
    add('WorkerGroup','AWS::EC2::SecurityGroup',{'GroupDescription':'S3 scan worker egress only','VpcId':R('VpcId'),
        'SecurityGroupEgress':[{'IpProtocol':'tcp','FromPort':3310,'ToPort':3310,'DestinationSecurityGroupId':R('ScannerGroup')},
                              {'IpProtocol':'tcp','FromPort':443,'ToPort':443,'CidrIp':'0.0.0.0/0'}]},
        'Private scan worker has no inbound listener',['S3 traffic uses a gateway endpoint; no NAT or database access.'])
    add('ScannerIngress','AWS::EC2::SecurityGroupIngress',{'GroupId':R('ScannerGroup'),'IpProtocol':'tcp',
        'FromPort':3310,'ToPort':3310,'SourceSecurityGroupId':R('WorkerGroup')},
        'Accept antivirus streams solely from the independent worker',['Never expose the daemon publicly.'])
    add('S3Endpoint','AWS::EC2::VPCEndpoint',{'VpcId':R('VpcId'),'VpcEndpointType':'Gateway',
        'ServiceName':S('com.amazonaws.${AWS::Region}.s3'),'RouteTableIds':[R('RouteTableId')]},
        'Reach S3 privately without a paid NAT gateway',['Preserve each caller IAM and bucket-policy enforcement.'])
    add('Namespace','AWS::ServiceDiscovery::PrivateDnsNamespace',{'Name':'campushub.internal','Vpc':R('VpcId')},
        'Stable private daemon discovery',['No public DNS record or endpoint.'])
    add('Discovery','AWS::ServiceDiscovery::Service',{'Name':'clamav','NamespaceId':R('Namespace'),
        'DnsConfig':{'DnsRecords':[{'Type':'A','TTL':10}],'RoutingPolicy':'MULTIVALUE'},
        'HealthCheckCustomConfig':{'FailureThreshold':1}},
        'ECS publishes healthy daemon addresses',['Use private A records and short cache lifetime.'])
    add('ScannerTask','AWS::ECS::TaskDefinition',{'Family':S('${AWS::StackName}-daemon'),'NetworkMode':'awsvpc',
        'RequiresCompatibilities':['FARGATE'],'Cpu':'512','Memory':'3072','ExecutionRoleArn':R('ExecutionRoleArn'),
        'RuntimePlatform':{'CpuArchitecture':'X86_64','OperatingSystemFamily':'LINUX'},
        'ContainerDefinitions':[{'Name':'clamav','Essential':True,
            'Image':'clamav/clamav@sha256:cc5dfc094ba3afcec914ce00a860e9263d24ac6625131fc69c943cdd2bae5f56',
            'PortMappings':[{'ContainerPort':3310,'Protocol':'tcp'}],
            'HealthCheck':{'Command':['CMD','clamdcheck.sh'],'Interval':30,'Timeout':10,'StartPeriod':300,'Retries':3},
            'LogConfiguration':{'LogDriver':'awslogs','Options':{'awslogs-group':R('ScannerLogs'),
                'awslogs-region':R('AWS::Region'),'awslogs-stream-prefix':'daemon'}}}]},
        'Dedicated antivirus process with signature updates',['No task IAM role, database credentials or document storage credentials; allow memory for signature reloads.'])
    add('ScannerService','AWS::ECS::Service',{'Cluster':R('Cluster'),'ServiceName':S('${AWS::StackName}-clamav'),
        'LaunchType':'FARGATE','DesiredCount':1,'TaskDefinition':R('ScannerTask'),
        'DeploymentConfiguration':{'MinimumHealthyPercent':100,'MaximumPercent':200,
                                   'DeploymentCircuitBreaker':{'Enable':True,'Rollback':True}},
        'NetworkConfiguration':{'AwsvpcConfiguration':{'AssignPublicIp':'ENABLED','Subnets':R('Subnets'),
                                                      'SecurityGroups':[R('ScannerGroup')]}},
        'ServiceRegistries':[{'RegistryArn':A('Discovery','Arn')}]},
        'Restart failed scanners and retain a healthy daemon during updates',
        ['Public IP is outbound-only under the security group; the scanner is reachable only privately.'],DependsOn='ScannerIngress')
    add('Failures','AWS::SQS::Queue',{'SqsManagedSseEnabled':True,'MessageRetentionPeriod':1209600},
        'Retain failed scan events for investigation',['Never discard failed scans or treat them as clean.'],
        DeletionPolicy='RetainExceptOnCreate',UpdateReplacePolicy='Retain')
    add('ScanQueue','AWS::SQS::Queue',{'SqsManagedSseEnabled':True,'VisibilityTimeout':540,
        'MessageRetentionPeriod':86400,'RedrivePolicy':{'deadLetterTargetArn':A('Failures','Arn'),'maxReceiveCount':3}},
        'Buffer scans with bounded worker concurrency on the account plan',
        ['Pending content remains unreadable; exhausted retries go to the failure queue.'],
        DeletionPolicy='RetainExceptOnCreate',UpdateReplacePolicy='Retain')
    add('ScanQueuePolicy','AWS::SQS::QueuePolicy',{'Queues':[R('ScanQueue')],'PolicyDocument':{'Version':'2012-10-17',
        'Statement':[{'Effect':'Allow','Principal':{'Service':'s3.amazonaws.com'},'Action':'sqs:SendMessage',
            'Resource':A('ScanQueue','Arn'),'Condition':{'ArnEquals':{'aws:SourceArn':S('arn:${AWS::Partition}:s3:::${DocumentsBucket}')},
            'StringEquals':{'aws:SourceAccount':R('AWS::AccountId')}}}]}},
        'Accept automatic scan events only from the designated bucket',['Pin source account and bucket.'])
    add('WorkerRole','AWS::IAM::Role',{'AssumeRolePolicyDocument':{'Version':'2012-10-17','Statement':[
        {'Effect':'Allow','Principal':{'Service':'lambda.amazonaws.com'},'Action':'sts:AssumeRole'}]},
        'ManagedPolicyArns':[S('arn:${AWS::Partition}:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole')],
        'Policies':[{'PolicyName':'IndependentDocumentScanResults','PolicyDocument':{'Version':'2012-10-17','Statement':[
            {'Effect':'Allow','Action':['s3:GetObject','s3:GetObjectVersion','s3:GetObjectTagging','s3:GetObjectVersionTagging',
                                       's3:PutObjectTagging','s3:PutObjectVersionTagging'],
             'Resource':S('arn:${AWS::Partition}:s3:::${DocumentsBucket}/*')},
            {'Effect':'Allow','Action':'sqs:SendMessage','Resource':A('Failures','Arn')},
            {'Effect':'Allow','Action':['sqs:ReceiveMessage','sqs:DeleteMessage','sqs:GetQueueAttributes'],
             'Resource':A('ScanQueue','Arn')} ]}}]},
        'Only the independent worker may attest scan results',['Application role must never receive object tagging rights; no DB or secret access.'])
    add('Worker','AWS::Lambda::Function',{'Runtime':'python3.12','Handler':'index.handler','Architectures':['arm64'],
        'Role':A('WorkerRole','Arn'),'Timeout':90,'MemorySize':512,
        'LoggingConfig':{'LogGroup':R('WorkerLogs')},'DeadLetterConfig':{'TargetArn':A('Failures','Arn')},
        'VpcConfig':{'SubnetIds':R('Subnets'),'SecurityGroupIds':[R('WorkerGroup')]},
        'Environment':{'Variables':{'DOCUMENTS_BUCKET':R('DocumentsBucket'),'CLAMAV_HOST':'clamav.campushub.internal'}},
        'Code':{'ZipFile':Path(__file__).with_name('scanner_worker.py').read_text()}},
        'Version-aware S3 scan event consumer',['No clean tag on failure; concurrency bounded; no public function URL.'],DependsOn='S3Endpoint')
    # A nonzero SQS batch window can buffer low-traffic uploads for 20 seconds,
    # exhausting the API's fail-closed scan deadline before the worker starts.
    add('QueueConsumer','AWS::Lambda::EventSourceMapping',{'FunctionName':R('Worker'),
        'EventSourceArn':A('ScanQueue','Arn'),'BatchSize':1,'MaximumBatchingWindowInSeconds':0,
        'ScalingConfig':{'MaximumConcurrency':2},'FunctionResponseTypes':['ReportBatchItemFailures'],'Enabled':True},
        'Limit real scanner work without reserving unavailable Lambda account capacity',
        ['At most two queue-driven workers; retry only failed messages.'])
    add('FailedMessageMetric','AWS::Logs::MetricFilter',{'LogGroupName':R('WorkerLogs'),
        'FilterPattern':'{ $.failed_messages = * }','MetricTransformations':[{'MetricNamespace':'CampusHub/Operations',
        'MetricName':'DocumentScanFailedMessages','MetricValue':'$.failed_messages','DefaultValue':0,'Unit':'Count'}]},
        'Expose partial scan failures immediately',['Never log document identifiers or contents.'])
    for name, properties in {
        'WorkerErrors':{'Namespace':'AWS/Lambda','MetricName':'Errors','Dimensions':[{'Name':'FunctionName','Value':R('Worker')}]},
        'FailedMessages':{'Namespace':'CampusHub/Operations','MetricName':'DocumentScanFailedMessages'},
        'ScanFailures':{'Namespace':'AWS/SQS','MetricName':'ApproximateNumberOfMessagesVisible','Dimensions':[{'Name':'QueueName','Value':A('Failures','QueueName')}]},
    }.items():
        properties.update({'AlarmName':S('campushub-ops-${AWS::StackName}-'+name),'Statistic':'Sum','Period':300,
            'EvaluationPeriods':1,'Threshold':0,'ComparisonOperator':'GreaterThanThreshold','TreatMissingData':'notBreaching',
            'AlarmActions':[R('AlertsTopicArn')],'OKActions':[R('AlertsTopicArn')]})
        add(name,'AWS::CloudWatch::Alarm',properties,'Page the owner on scanner failures',['An unavailable scanner must never silently accept an upload.'])
    template['Outputs'] = {'WorkerArn':{'Value':A('Worker','Arn')},'WorkerName':{'Value':R('Worker')},
        'WorkerRoleArn':{'Value':A('WorkerRole','Arn')},'ScannerService':{'Value':R('ScannerService')},
        'ScannerHostname':{'Value':'clamav.campushub.internal'},'FailuresQueueArn':{'Value':A('Failures','Arn')},
        'ScanQueueArn':{'Value':A('ScanQueue','Arn')},'ScanQueueUrl':{'Value':R('ScanQueue')},
        'ScannerGroupId':{'Value':R('ScannerGroup')}}
    return template


if __name__ == '__main__':
    Path(__file__).with_name('scanner-stack.json').write_text(json.dumps(build(),indent=2)+'\n')
