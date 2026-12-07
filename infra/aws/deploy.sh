#!/usr/bin/env bash
# Build and deploy an update after the initial database restore has succeeded.
# Uses the caller's short-lived AWS credentials; never stores access keys.
set -euo pipefail
cd "$(dirname "$0")/../.."
region="${AWS_REGION:-ap-south-1}"
stack="${CAMPUSHUB_STACK:-campushub-live}"
tag="$(git rev-parse --short HEAD)-$(date -u +%Y%m%d%H%M%S)"
outputs="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" --query 'Stacks[0].Outputs' --output json)"
output() { python3 -c 'import json,sys; print(next(x["OutputValue"] for x in json.load(sys.stdin) if x["OutputKey"]==sys.argv[1]))' "$1" <<< "$outputs"; }
repository="$(output RepositoryUri)"
registry="${repository%%/*}"
aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "$registry"
docker build --platform linux/amd64 --build-arg INSTALL_DEV=false -t "$repository:$tag" backend
docker push "$repository:$tag"

# Run migrations with the owner role before exposing the new API image.
task="$(aws ecs describe-task-definition --region "$region" --task-definition "$(output MigrationTaskDefinition)" --query taskDefinition --output json)"
definition="$(python3 -c 'import json,sys; d=json.load(sys.stdin); [d.pop(k,None) for k in ["taskDefinitionArn","revision","status","requiresAttributes","compatibilities","registeredAt","registeredBy"]]; d["containerDefinitions"][0]["image"]=sys.argv[1]; d["containerDefinitions"][0]["command"]=["--schema-only"]; print(json.dumps(d))' "$repository:$tag" <<< "$task")"
task_arn="$(aws ecs register-task-definition --region "$region" --cli-input-json "$definition" --query taskDefinition.taskDefinitionArn --output text)"
network="awsvpcConfiguration={subnets=[$(output PublicSubnetA),$(output PublicSubnetB)],securityGroups=[$(output TaskSecurityGroup)],assignPublicIp=ENABLED}"
run="$(aws ecs run-task --region "$region" --cluster "$(output ClusterName)" --launch-type FARGATE --task-definition "$task_arn" --network-configuration "$network" --query 'tasks[0].taskArn' --output text)"
aws ecs wait tasks-stopped --region "$region" --cluster "$(output ClusterName)" --tasks "$run"
exit_code="$(aws ecs describe-tasks --region "$region" --cluster "$(output ClusterName)" --tasks "$run" --query 'tasks[0].containers[0].exitCode' --output text)"
test "$exit_code" = "0" || { echo 'Migration failed; API was not updated.' >&2; exit 1; }

parameters="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" --query 'Stacks[0].Parameters' --output json | python3 -c 'import json,sys; print(json.dumps([{"ParameterKey":p["ParameterKey"],**({"ParameterValue":sys.argv[1]} if p["ParameterKey"]=="ImageTag" else {"UsePreviousValue":True})} for p in json.load(sys.stdin)]))' "$tag")"
aws cloudformation update-stack --region "$region" --stack-name "$stack" --use-previous-template --capabilities CAPABILITY_IAM --parameters "$parameters"
aws cloudformation wait stack-update-complete --region "$region" --stack-name "$stack"
echo 'Backend deployment completed.'
