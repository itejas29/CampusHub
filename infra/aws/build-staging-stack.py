"""Generate synthetic staging with isolated signing/access secrets and storage."""
import json
from pathlib import Path

R=lambda name:{'Ref':name}
S=lambda value:{'Fn::Sub':value}
A=lambda name,key:{'Fn::GetAtt':[name,key]}


def build():
    result={'AWSTemplateFormatVersion':'2010-09-09',
        'Description':'Ephemeral CampusHub synthetic staging. No live database, document bucket, user roster or signing secret is attached.',
        'Metadata':{'AWSToolsMetrics':{'AWSAgentToolkit':'aws-cloudformation@3'}},
        'Parameters':{'VpcId':{'Type':'AWS::EC2::VPC::Id'},'Subnets':{'Type':'List<AWS::EC2::Subnet::Id>'},
            'Cluster':{'Type':'String'},'InfrastructureRoleArn':{'Type':'String'},'Image':{'Type':'String'},
            'ScannerGroupId':{'Type':'AWS::EC2::SecurityGroup::Id'}},'Resources':{},'Outputs':{}}
    resources=result['Resources']
    def add(name,kind,properties,why,must):
        resources[name]={'Type':kind,'Properties':properties,'Metadata':{'com.aws.cloudformation.Context':{'why':why,'must':must}}}
    for name,purpose in [('SigningSecret','Independent staging JWT signing'),('AccessSecret','Private server-to-server staging access')]:
        add(name,'AWS::SecretsManager::Secret',{'Description':purpose,
            'GenerateSecretString':{'PasswordLength':64,'ExcludePunctuation':True,'IncludeSpace':False}},
            purpose,['Never reuse live secrets or expose values to browser assets.'])
    add('Logs','AWS::Logs::LogGroup',{'LogGroupName':S('/campushub/${AWS::StackName}/api'),'RetentionInDays':14},
        'Staging diagnostics',['Synthetic records only; no secret or token logging.'])
    add('Group','AWS::EC2::SecurityGroup',{'VpcId':R('VpcId'),'GroupDescription':'Isolated staging API; no database egress',
        'SecurityGroupEgress':[{'IpProtocol':'tcp','FromPort':443,'ToPort':443,'CidrIp':'0.0.0.0/0'},
            {'IpProtocol':'tcp','FromPort':3310,'ToPort':3310,'DestinationSecurityGroupId':R('ScannerGroupId')}]},
        'Separate staging traffic from live database access',['No port 5432 egress or live DB security-group membership.'])
    add('ScannerIngress','AWS::EC2::SecurityGroupIngress',{'GroupId':R('ScannerGroupId'),'IpProtocol':'tcp',
        'FromPort':3310,'ToPort':3310,'SourceSecurityGroupId':R('Group')},
        'Allow synthetic staging uploads to use the private antivirus service',['Source is only the staging task security group.'])
    add('ExecutionRole','AWS::IAM::Role',{'AssumeRolePolicyDocument':{'Version':'2012-10-17','Statement':[
        {'Effect':'Allow','Principal':{'Service':'ecs-tasks.amazonaws.com'},'Action':'sts:AssumeRole'}]},
        'ManagedPolicyArns':[S('arn:${AWS::Partition}:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy')],
        'Policies':[{'PolicyName':'StagingKeysOnly','PolicyDocument':{'Version':'2012-10-17','Statement':[
            {'Effect':'Allow','Action':'secretsmanager:GetSecretValue','Resource':[R('SigningSecret'),R('AccessSecret')]}]}}]},
        'Inject only staging secrets at task launch',['No live data-secret or documents access.'])
    env={'ENVIRONMENT':'staging','DEBUG':'false','CAMPUSHUB_ISOLATED_STAGING':'true',
        'DATABASE_URL':'sqlite:////tmp/campushub-stage/campushub.db','AWS_DATABASE_SECRET_ARN':'',
        'STORAGE_BACKEND':'local','LOCAL_STORAGE_DIR':'/tmp/campushub-stage/uploads',
        'CAMPUSHUB_SEED_SYNTHETIC':'1','CAMPUSHUB_SEED_SKIP_PRIVATE':'1','DEMO_MODE':'true',
        'RUN_MIGRATIONS':'false','SEED_ON_START':'false','MALWARE_SCAN_MODE':'clamav',
        'CLAMAV_HOST':'clamav.campushub.internal','MALWARE_SCAN_TIMEOUT_SECONDS':'20'}
    add('Api','AWS::ECS::ExpressGatewayService',{'Cluster':R('Cluster'),'ServiceName':'staging',
        'ExecutionRoleArn':A('ExecutionRole','Arn'),'InfrastructureRoleArn':R('InfrastructureRoleArn'),
        'Cpu':'256','Memory':'1024','HealthCheckPath':'/health',
        'NetworkConfiguration':{'Subnets':R('Subnets'),'SecurityGroups':[R('Group')]},
        'ScalingTarget':{'MinTaskCount':1,'MaxTaskCount':1,'AutoScalingMetric':'AVERAGE_CPU','AutoScalingTargetValue':70},
        'PrimaryContainer':{'Image':R('Image'),'ContainerPort':8000,
            'AwsLogsConfiguration':{'LogGroup':R('Logs'),'LogStreamPrefix':'api'},
            'Environment':[{'Name':key,'Value':value} for key,value in env.items()],
            'Secrets':[{'Name':'SECRET_KEY','ValueFrom':R('SigningSecret')},{'Name':'STAGING_ACCESS_KEY','ValueFrom':R('AccessSecret')}]}},
        'Shared preview API with synthetic data and private gateway key',
        ['Single task for SQLite; synthetic data resets on redeploy; no live task role or database credentials.'])
    result['Outputs']={'ApiEndpoint':{'Value':A('Api','Endpoint')},'AccessSecretArn':{'Value':R('AccessSecret')},
        'SecurityGroup':{'Value':R('Group')},'ExecutionRoleArn':{'Value':A('ExecutionRole','Arn')}}
    return result


if __name__ == '__main__':
    Path(__file__).with_name('staging-stack.json').write_text(json.dumps(build(),indent=2)+'\n')
