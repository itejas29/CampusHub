"""Turn an existing migration/seed definition into a schema-only update task."""
from __future__ import annotations

import json
import sys


def prepare(definition: dict, image: str) -> dict:
    allowed = ("family", "taskRoleArn", "executionRoleArn", "networkMode",
               "containerDefinitions", "requiresCompatibilities", "cpu", "memory",
               "runtimePlatform", "ephemeralStorage", "volumes")
    result = {key: definition[key] for key in allowed if key in definition}
    if len(result["containerDefinitions"]) != 1:
        raise ValueError("Expected exactly one migration container")
    container = result["containerDefinitions"][0]
    container["image"] = image
    # In particular, never inherit the demo SeedTask's shell command.
    container["entryPoint"] = ["python", "-m", "ops.aws_migrate"]
    container["command"] = ["--schema-only"]
    for item in container.get("environment", []):
        if item["name"] in {"SEED_ON_START", "RUN_MIGRATIONS"}:
            item["value"] = "false"
    return result


def main() -> None:
    json.dump(prepare(json.load(sys.stdin), sys.argv[1]), sys.stdout)


if __name__ == "__main__":
    main()
