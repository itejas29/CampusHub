#!/usr/bin/env bash
# Used by GitHub Actions and operators. Never restores data or starts a seed.
set -euo pipefail
cd "$(dirname "$0")/../.."
region="${AWS_REGION:-ap-south-1}"
stack="${CAMPUSHUB_STACK:-campushub-live}"
case "$stack" in
  campushub-live|campushub-demo) ;;
  *) echo 'Unsupported deployment stack.' >&2; exit 1 ;;
esac
account="$(aws sts get-caller-identity --query Account --output text)"
test "$account" = "${CAMPUSHUB_AWS_ACCOUNT:-467894634190}" || {
  echo 'AWS account does not match the deployment target.' >&2; exit 1;
}
tag="${CAMPUSHUB_IMAGE_TAG:-$(git rev-parse --short HEAD)-$(date -u +%Y%m%d%H%M%S)}"
[[ "$tag" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo 'Invalid image tag.' >&2; exit 1; }
outputs="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" --query 'Stacks[0].Outputs' --output json)"
output() { python3 -c 'import json,sys; print(next(x["OutputValue"] for x in json.load(sys.stdin) if x["OutputKey"]==sys.argv[1]))' "$1" <<< "$outputs"; }
repository="$(output RepositoryUri)"
registry="${repository%%/*}"
if [ "${CAMPUSHUB_SKIP_BUILD:-false}" != 'true' ]; then
  aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "$registry"
  docker build --platform linux/amd64 --build-arg INSTALL_DEV=false -t "$repository:$tag" backend
  docker push "$repository:$tag"
else
  # A failed or mistagged build must stop before any migration is run.
  aws ecr describe-images --region "$region" --repository-name "${repository#*/}" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text >/dev/null
fi

# A synthetic staging rollout must succeed before touching the live database.
# It uses separate secrets/storage and has no live data role. The caller can
# update only its pre-provisioned stack; CI cannot create or administer roles.
if [ "$stack" = 'campushub-live' ]; then
  stage_stack='campushub-staging'
  stage_parameters="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stage_stack" --query 'Stacks[0].Parameters' --output json | python3 -c 'import json,sys; print(json.dumps([{"ParameterKey":p["ParameterKey"],**({"ParameterValue":sys.argv[1]} if p["ParameterKey"]=="Image" else {"UsePreviousValue":True})} for p in json.load(sys.stdin)]))' "$repository:$tag")"
  aws cloudformation update-stack --region "$region" --stack-name "$stage_stack" --use-previous-template --no-disable-rollback --capabilities CAPABILITY_IAM --parameters "$stage_parameters"
  aws cloudformation wait stack-update-complete --region "$region" --stack-name "$stage_stack"
  stage_endpoint="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stage_stack" --query "Stacks[0].Outputs[?OutputKey=='ApiEndpoint'].OutputValue | [0]" --output text)"
  curl --fail --silent --show-error --retry 8 --retry-delay 5 --retry-all-errors --max-time 20 "$stage_endpoint/ready"
  stage_gate="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 "$stage_endpoint/api/v1/auth/config")"
  test "$stage_gate" = '403' || { echo 'Staging access isolation check failed; production was not changed.' >&2; exit 1; }
fi

# New code runs migrations separately. Live uses the owner migration role;
# demo uses its own database role, which has no access to the live database.
task="$(aws ecs describe-task-definition --region "$region" --task-definition "$(output MigrationTaskDefinition)" --query taskDefinition --output json)"
definition="$(python3 infra/aws/prepare-migration.py "$repository:$tag" <<< "$task")"
task_arn="$(aws ecs register-task-definition --region "$region" --cli-input-json "$definition" --query taskDefinition.taskDefinitionArn --output text)"
network="awsvpcConfiguration={subnets=[$(output PublicSubnetA),$(output PublicSubnetB)],securityGroups=[$(output TaskSecurityGroup)],assignPublicIp=ENABLED}"
run_response="$(aws ecs run-task --region "$region" --cluster "$(output ClusterName)" --launch-type FARGATE --task-definition "$task_arn" --network-configuration "$network" --output json)"
run="$(python3 -c 'import json,sys; r=json.load(sys.stdin); assert not r.get("failures"), "ECS could not start migration"; assert len(r.get("tasks",[]))==1, "Migration task missing"; print(r["tasks"][0]["taskArn"])' <<< "$run_response")"
aws ecs wait tasks-stopped --region "$region" --cluster "$(output ClusterName)" --tasks "$run"
exit_code="$(aws ecs describe-tasks --region "$region" --cluster "$(output ClusterName)" --tasks "$run" --query 'tasks[0].containers[0].exitCode' --output text)"
test "$exit_code" = '0' || { echo 'Migration failed; API was not updated.' >&2; exit 1; }

parameters="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" --query 'Stacks[0].Parameters' --output json | python3 -c 'import json,sys; print(json.dumps([{"ParameterKey":p["ParameterKey"],**({"ParameterValue":sys.argv[1]} if p["ParameterKey"]=="ImageTag" else {"UsePreviousValue":True})} for p in json.load(sys.stdin)]))' "$tag")"
aws cloudformation update-stack --region "$region" --stack-name "$stack" --use-previous-template --no-disable-rollback --capabilities CAPABILITY_IAM --parameters "$parameters"
aws cloudformation wait stack-update-complete --region "$region" --stack-name "$stack"

# Check the backend directly; Vercel holds frontend promotion until this job succeeds.
endpoint="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" --query "Stacks[0].Outputs[?OutputKey=='ApiEndpoint'].OutputValue | [0]" --output text)"
curl --fail --silent --show-error --retry 8 --retry-delay 5 --retry-all-errors --max-time 20 "$endpoint/health"
echo
printf 'Backend deployment completed: %s (%s)\n' "$stack" "$tag"
