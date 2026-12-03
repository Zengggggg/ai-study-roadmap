"""Publish an immutable release and roll it out to preconfigured ECS services."""

import argparse
import copy
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
IMAGES = {
    **{
        f"{service}-service": f"services/{service}-service/Dockerfile"
        for service in (
            "identity",
            "conversation",
            "agent",
            "ticket",
            "booking",
            "knowledge",
        )
    },
    "api-gateway": "gateway/Dockerfile.api",
    "frontend": "frontend/Dockerfile",
    "gateway": "gateway/Dockerfile",
}
API_SERVICES = {
    f"{name.removesuffix('-service')}-api": name
    for name in IMAGES
    if name.endswith("-service")
}
WORKER_IMAGES = {
    "conversation-event-worker": "conversation-service",
    "agent-worker": "agent-service",
    "ticket-worker": "ticket-service",
    "booking-worker": "booking-service",
    "knowledge-worker": "knowledge-service",
}
OUTBOX_IMAGES = {
    f"{image.removesuffix('-service')}-outbox": image
    for image in WORKER_IMAGES.values()
}
PHASES = (
    API_SERVICES,
    WORKER_IMAGES,
    OUTBOX_IMAGES,
    {"frontend": "frontend", "api-gateway": "api-gateway"},
    {"gateway": "gateway"},
)
WORKLOADS = {name: image for phase in PHASES for name, image in phase.items()}
REGISTER_FIELDS = {
    "family",
    "taskRoleArn",
    "executionRoleArn",
    "networkMode",
    "containerDefinitions",
    "volumes",
    "placementConstraints",
    "requiresCompatibilities",
    "cpu",
    "memory",
    "pidMode",
    "ipcMode",
    "proxyConfiguration",
    "inferenceAccelerators",
    "ephemeralStorage",
    "runtimePlatform",
    "enableFaultInjection",
}
MANIFEST = ROOT / "release-images.json"
PREVIOUS = ROOT / "previous-task-definitions.json"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
GOOGLE_OAUTH_SECRET_KEYS = (
    "GOOGLE_OAUTH_CLIENT_ID",
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "GOOGLE_TOKEN_ENCRYPTION_KEY",
)
GOOGLE_OAUTH_CALLBACK = "/api/v1/auth/google/callback"


def sh(argv, *, capture=False, stdin=None, env=None):
    result = subprocess.run(
        argv,
        cwd=ROOT,
        check=False,
        stdout=subprocess.PIPE if capture else None,
        input=stdin,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if result.returncode:
        name = " ".join(argv[:3]) if argv[0] == "aws" else argv[0]
        raise RuntimeError(f"{name} exited with status {result.returncode}")
    return result.stdout


def aws(*args, payload=None):
    command = ["aws", *args, "--output", "json", "--no-cli-pager"]
    if payload is None:
        output = sh(command, capture=True)
    else:
        with tempfile.TemporaryDirectory(prefix="ecs-release-input-") as directory:
            payload_file = Path(directory) / "input.json"
            write_json(payload_file, payload)
            output = sh(
                [*command, "--cli-input-json", f"file://{payload_file.as_posix()}"],
                capture=True,
            )
    return json.loads(output) if output.strip() else {}


def require_env(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Set {name} before running this job.")
    return value


def release_coordinates():
    sha = require_env("CI_COMMIT_SHA")
    region = require_env("AWS_REGION")
    registry = require_env("ECR_REGISTRY")
    prefix = require_env("ECR_REPOSITORY_PREFIX")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError("CI_COMMIT_SHA must be a full Git commit SHA.")
    if not re.fullmatch(
        rf"[0-9]{{12}}\.dkr\.ecr\.{re.escape(region)}\.amazonaws\.com", registry
    ):
        raise RuntimeError("ECR_REGISTRY must be a private ECR registry in AWS_REGION.")
    if not re.fullmatch(r"[a-z0-9]+(?:[._/-][a-z0-9]+)*", prefix):
        raise RuntimeError(
            "ECR_REPOSITORY_PREFIX must be a repository namespace without a trailing slash."
        )
    return sha, registry, prefix


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def tagged_digest(repository, tag):
    digests = aws(
        "ecr",
        "list-images",
        "--repository-name",
        repository,
        "--filter",
        "tagStatus=TAGGED",
        "--query",
        f"imageIds[?imageTag=='{tag}'].imageDigest",
    )
    if not digests:
        return None
    if len(digests) != 1 or not DIGEST.fullmatch(digests[0]):
        raise RuntimeError(
            f"ECR did not return one valid digest for {repository}:{tag}."
        )
    return digests[0]


def publish():
    sha, registry, prefix = release_coordinates()
    if MANIFEST.exists():
        MANIFEST.unlink()
    images = {}
    with tempfile.TemporaryDirectory(prefix="ecs-release-docker-") as docker_config:
        env = {**os.environ, "DOCKER_CONFIG": docker_config, "DOCKER_BUILDKIT": "1"}
        password = sh(["aws", "ecr", "get-login-password"], capture=True)
        sh(
            ["docker", "login", "--username", "AWS", "--password-stdin", registry],
            stdin=password,
            env=env,
        )
        for image, dockerfile in IMAGES.items():
            repository = f"{prefix}/{image}"
            uri = f"{registry}/{repository}"
            tag = f"{uri}:{sha}"
            digest = tagged_digest(repository, sha)
            if digest:
                scanned = f"{uri}@{digest}"
                sh(["docker", "pull", "--platform", "linux/amd64", scanned], env=env)
            else:
                scanned = tag
                sh(
                    [
                        "docker",
                        "build",
                        "--platform",
                        "linux/amd64",
                        "-f",
                        dockerfile,
                        "-t",
                        tag,
                        ".",
                    ],
                    env=env,
                )
            sh(
                [
                    "trivy",
                    "image",
                    "--image-src",
                    "docker",
                    "--scanners",
                    "vuln",
                    "--severity",
                    "CRITICAL",
                    "--exit-code",
                    "1",
                    "--no-progress",
                    "--timeout",
                    "15m",
                    scanned,
                ],
                env=env,
            )
            if digest is None:
                sh(["docker", "push", tag], env=env)
                for attempt in range(5):
                    digest = tagged_digest(repository, sha)
                    if digest is not None or attempt == 4:
                        break
                    time.sleep(2)
            if digest is None:
                raise RuntimeError(f"Could not confirm the pushed image {tag}.")
            images[image] = f"{uri}@{digest}"
    write_json(MANIFEST, {"commit": sha, "images": images})


def deployment_images():
    sha, registry, prefix = release_coordinates()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    images = manifest["images"]
    if manifest["commit"] != sha or images.keys() != IMAGES.keys():
        raise RuntimeError(
            "The image artifact does not match this commit and workload set."
        )
    for name, uri in images.items():
        repository, delimiter, digest = uri.partition("@")
        if (
            repository != f"{registry}/{prefix}/{name}"
            or not delimiter
            or not DIGEST.fullmatch(digest)
        ):
            raise RuntimeError(f"Unexpected image reference for {name}.")
    return images


def describe_services(cluster, names):
    result = aws("ecs", "describe-services", "--cluster", cluster, "--services", *names)
    found = {service["serviceName"]: service for service in result.get("services", [])}
    if (
        result.get("failures")
        or found.keys() != set(names)
        or any(s["status"] != "ACTIVE" for s in found.values())
    ):
        raise RuntimeError(
            f"Expected active ECS services in {cluster}: {', '.join(names)}."
        )
    return found


def describe_task_definition(arn):
    result = aws(
        "ecs", "describe-task-definition", "--task-definition", arn, "--include", "TAGS"
    )
    task_definition = result["taskDefinition"]
    runtime = task_definition.get("runtimePlatform", {})
    if (
        task_definition["networkMode"] != "awsvpc"
        or "FARGATE" not in task_definition.get("requiresCompatibilities", [])
        or runtime.get("cpuArchitecture", "X86_64") != "X86_64"
        or runtime.get("operatingSystemFamily", "LINUX") != "LINUX"
        or len(task_definition["containerDefinitions"]) != 1
    ):
        raise RuntimeError(
            f"{arn} must be a single-container Linux/x86_64 Fargate task."
        )
    template = {
        key: value for key, value in task_definition.items() if key in REGISTER_FIELDS
    }
    tags = [tag for tag in result.get("tags", []) if not tag["key"].startswith("aws:")]
    if tags:
        template["tags"] = tags
    return template


def register(template):
    return aws("ecs", "register-task-definition", payload=template)["taskDefinition"][
        "taskDefinitionArn"
    ]


def migrate(cluster, service, template, commands):
    migration = copy.deepcopy(template)
    migration["family"] += "-migration"
    app = migration["containerDefinitions"][0]
    app.pop("healthCheck", None)
    app.pop("entryPoint", None)
    arn = register(migration)
    for command in commands:
        request = {
            "cluster": cluster,
            "taskDefinition": arn,
            "launchType": "FARGATE",
            "networkConfiguration": service["networkConfiguration"],
            "overrides": {
                "containerOverrides": [{"name": app["name"], "command": command}]
            },
        }
        result = aws("ecs", "run-task", payload=request)
        if result.get("failures") or len(result.get("tasks", [])) != 1:
            raise RuntimeError(
                f"Could not start migration for {service['serviceName']}."
            )
        task = result["tasks"][0]["taskArn"]
        print(f"Waiting for {service['serviceName']} migration {task}", flush=True)
        aws("ecs", "wait", "tasks-stopped", "--cluster", cluster, "--tasks", task)
        result = aws("ecs", "describe-tasks", "--cluster", cluster, "--tasks", task)
        stopped = result["tasks"][0]
        if not any(
            c["name"] == app["name"] and c.get("exitCode") == 0
            for c in stopped["containers"]
        ):
            raise RuntimeError(
                f"Migration failed for {service['serviceName']}. Inspect ECS task {task}."
            )


def verify_rollout(cluster, revisions):
    aws(
        "ecs", "wait", "services-stable", "--cluster", cluster, "--services", *revisions
    )
    # The AWS waiter can succeed before ECS reports the rollout state as COMPLETED.
    deadline = time.monotonic() + 120
    while True:
        pending = []
        for name, service in describe_services(cluster, revisions).items():
            requested = revisions[name]
            deployments = service["deployments"]
            primary = next((d for d in deployments if d["status"] == "PRIMARY"), {})
            state = primary.get("rolloutState", "COMPLETED")
            if (
                service["taskDefinition"] != requested
                or primary.get("taskDefinition") != requested
                or state == "FAILED"
            ):
                raise RuntimeError(
                    f"{name} did not stabilize on {requested}. Check ECS deployment events."
                )
            if (
                state != "COMPLETED"
                or len(deployments) != 1
                or service["runningCount"] != service["desiredCount"]
            ):
                pending.append(f"{name} ({state})")
        if not pending:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f"ECS rollout did not finish: {', '.join(pending)}.")
        time.sleep(10)


def configure_google_oauth(container, secret_arn, base_url):
    if not re.fullmatch(
        r"arn:[a-z0-9-]+:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[A-Za-z0-9/_+=.@!-]+",
        secret_arn,
    ):
        raise ValueError("GOOGLE_OAUTH_SECRET_ARN must be a full Secrets Manager ARN.")

    redirect_name = "GOOGLE_OAUTH_REDIRECT_URI"
    managed_names = (*GOOGLE_OAUTH_SECRET_KEYS, redirect_name)
    previous_environment = container.get("environment", [])
    previous_secrets = container.get("secrets", [])
    environment = [
        item for item in previous_environment if item["name"] not in managed_names
    ]
    environment.append({
        "name": redirect_name,
        "value": base_url + GOOGLE_OAUTH_CALLBACK,
    })
    secrets = [item for item in previous_secrets if item["name"] not in managed_names]
    secrets.extend(
        {"name": key, "valueFrom": f"{secret_arn}:{key}::"}
        for key in GOOGLE_OAUTH_SECRET_KEYS
    )
    container.update(environment=environment, secrets=secrets)
    return environment != previous_environment or secrets != previous_secrets


def check_routes(base_url, *, require_google=False):
    routes = (
        ("/", "text/html"),
        ("/health/live", "status"),
        ("/api/v1/auth/me", "authenticated"),
    )
    for route, expectation in routes:
        for attempt in range(5):
            try:
                with urlopen(base_url + route, timeout=10) as response:
                    if expectation == "text/html":
                        passed = response.headers.get_content_type() == expectation
                    else:
                        body = json.load(response)
                        passed = (
                            body.get("status") == "ok"
                            if expectation == "status"
                            else (
                                body.get("authenticated") is False
                                and (
                                    not require_google
                                    or body.get("google_configured") is True
                                )
                            )
                        )
                    if passed:
                        break
            except (OSError, ValueError):
                pass
            if attempt == 4:
                raise RuntimeError(f"Smoke check failed for {route}.")
            time.sleep(5)
        print(f"Smoke check passed for {route}", flush=True)


def deploy():
    cluster = require_env("ECS_CLUSTER")
    base_url = require_env("ECS_SMOKE_BASE_URL").rstrip("/")
    parsed = urlsplit(base_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "ECS_SMOKE_BASE_URL must be the HTTPS origin of this environment."
        )
    images = deployment_images()
    previous = {}
    templates = {}
    services = {}
    start_stopped = os.getenv("ECS_START_ZERO_SERVICES") == "true"
    google_oauth_secret_arn = os.getenv("GOOGLE_OAUTH_SECRET_ARN", "").strip()

    for phase in PHASES:
        services.update(describe_services(cluster, phase))
    for name, service in services.items():
        deployment_config = service["deploymentConfiguration"]
        if (
            service["deploymentController"]["type"] != "ECS"
            or deployment_config.get("strategy", "ROLLING") != "ROLLING"
        ):
            raise RuntimeError(
                f"{name} must use the ECS rolling deployment controller."
            )
        breaker = deployment_config.get("deploymentCircuitBreaker", {})
        if not (breaker.get("enable") and breaker.get("rollback")):
            raise RuntimeError(
                f"Enable the deployment circuit breaker and rollback for {name}."
            )
        if service["desiredCount"] == 0 and not start_stopped:
            raise RuntimeError(
                f"{name} has desiredCount zero. Set ECS_START_ZERO_SERVICES only for an initial deployment."
            )
        if name in API_SERVICES and not service.get("networkConfiguration", {}).get(
            "awsvpcConfiguration"
        ):
            raise RuntimeError(
                f"{name} is missing the VPC networking for the migration task."
            )
        task_definition = service["taskDefinition"]
        previous[name] = {
            "taskDefinition": task_definition,
            "desiredCount": service["desiredCount"],
        }
        templates[name] = describe_task_definition(task_definition)

    identity_changed = False
    if google_oauth_secret_arn:
        identity_container = templates["identity-api"]["containerDefinitions"][0]
        identity_changed = configure_google_oauth(
            identity_container, google_oauth_secret_arn, base_url
        )

    write_json(PREVIOUS, {"cluster": cluster, "services": previous})
    for name in API_SERVICES:
        template = copy.deepcopy(templates[name])
        template["containerDefinitions"][0]["image"] = images[WORKLOADS[name]]
        commands = [["python", "-m", "alembic", "upgrade", "head"]]
        if name == "agent-api":
            commands.append(["python", "-m", "app.graph.checkpoints"])
        migrate(cluster, services[name], template, commands)

    for phase in PHASES:
        revisions = {}
        for name, image in phase.items():
            template = templates[name]
            app = template["containerDefinitions"][0]
            configuration_changed = name == "identity-api" and identity_changed
            if app["image"] != images[image] or configuration_changed:
                app["image"] = images[image]
                revision = register(template)
            else:
                revision = previous[name]["taskDefinition"]
            desired = services[name]["desiredCount"]
            if desired == 0 or revision != previous[name]["taskDefinition"]:
                scale = ("--desired-count", "1") if desired == 0 else ()
                aws(
                    "ecs",
                    "update-service",
                    "--cluster",
                    cluster,
                    "--service",
                    name,
                    "--task-definition",
                    revision,
                    *scale,
                )
            revisions[name] = revision
        verify_rollout(cluster, revisions)

    check_routes(base_url, require_google=bool(google_oauth_secret_arn))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("publish", "deploy"))
    args = parser.parse_args()
    try:
        (publish if args.command == "publish" else deploy)()
    except (KeyError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Release failed: {exc}\n")
