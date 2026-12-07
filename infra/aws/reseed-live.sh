#!/usr/bin/env bash
# One-off: replace the live database's data with the default (real ICT) seed.
# Run only by .github/workflows/reseed-live.yml after a typed confirmation.
# backend/ops/aws_reseed.py backs every table up to the documents bucket first.
set -euo pipefail
cd "$(dirname "$0")/../.."
region="${AWS_REGION:-ap-south-1}"
stack=campushub-live
account="$(aws sts get-caller-identity --query Account --output text)"
test "$account" = "${CAMPUSHUB_AWS_ACCOUNT:-467894634190}" || {
  echo 'AWS account does not match the deployment target.' >&2; exit 1;
}
outputs="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" --query 'Stacks[0].Outputs' --output json)"
output() { python3 -c 'import json,sys; print(next(x["OutputValue"] for x in json.load(sys.stdin) if x["OutputKey"]==sys.argv[1]))' "$1" <<< "$outputs"; }
# The image the live API runs now, so the seed matches the deployed code.
tag="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" --query "Stacks[0].Parameters[?ParameterKey=='ImageTag'].ParameterValue | [0]" --output text)"
[[ "$tag" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo 'Invalid image tag.' >&2; exit 1; }
repository="$(output RepositoryUri)"
echo "Reseeding $stack with image tag $tag"

task="$(aws ecs describe-task-definition --region "$region" --task-definition "$(output MigrationTaskDefinition)" --query taskDefinition --output json)"
definition="$(TASK_JSON="$task" python3 - "$repository:$tag" <<'PY'
import importlib.util, json, os, sys
spec = importlib.util.spec_from_file_location("prepare", "infra/aws/prepare-migration.py")
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
result = module.prepare(json.loads(os.environ["TASK_JSON"]), sys.argv[1])
container = result["containerDefinitions"][0]
container["entryPoint"] = ["python", "-m", "ops.aws_reseed"]
container.pop("command", None)
result["cpu"], result["memory"] = "512", "2048"
print(json.dumps(result))
PY
)"
task_arn="$(aws ecs register-task-definition --region "$region" --cli-input-json "$definition" --query taskDefinition.taskDefinitionArn --output text)"
network="awsvpcConfiguration={subnets=[$(output PublicSubnetA),$(output PublicSubnetB)],securityGroups=[$(output TaskSecurityGroup)],assignPublicIp=ENABLED}"
run_response="$(aws ecs run-task --region "$region" --cluster "$(output ClusterName)" --launch-type FARGATE --task-definition "$task_arn" --network-configuration "$network" --output json)"
run="$(python3 -c 'import json,sys; r=json.load(sys.stdin); assert not r.get("failures"), "ECS could not start the reseed"; assert len(r.get("tasks",[]))==1, "Reseed task missing"; print(r["tasks"][0]["taskArn"])' <<< "$run_response")"
echo "Reseed task: $run"
for attempt in 1 2 3; do
  aws ecs wait tasks-stopped --region "$region" --cluster "$(output ClusterName)" --tasks "$run" && break
done
exit_code="$(aws ecs describe-tasks --region "$region" --cluster "$(output ClusterName)" --tasks "$run" --query 'tasks[0].containers[0].exitCode' --output text)"
test "$exit_code" = '0' || { echo "Reseed failed (exit $exit_code). The pre-reseed backup is under ops-backups/ in the documents bucket; check the task log." >&2; exit 1; }
echo 'Live database reseeded with the real ICT data.'
