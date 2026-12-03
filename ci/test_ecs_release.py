import json
from pathlib import Path

import ecs_release as release
import pytest
from staging_dependencies import dependencies_template
from staging_workloads import workload_template


def test_environment_templates_keep_production_qdrant_credentials_in_ecs_secrets():
    template = workload_template()
    assert template["Parameters"]["AppEnvironment"]["Default"] == "staging"
    for logical_name in ("KnowledgeApiTask", "KnowledgeWorkerTask"):
        container = template["Resources"][logical_name]["Properties"]["ContainerDefinitions"][0]
        environment = {item["Name"]: item["Value"] for item in container["Environment"]}
        assert environment["QDRANT_URL"]["Fn::If"][2] == "http://qdrant:6333"
        assert environment["QDRANT_COLLECTION"] == {"Ref": "QdrantCollection"}
        assert "QDRANT_API_KEY" not in environment
        binding = container["Secrets"][-1]["Fn::If"]
        assert binding == [
            "UseQdrantCloud",
            {"Name": "QDRANT_API_KEY", "ValueFrom": {"Fn::Sub": "${QdrantSecretArn}:QDRANT_API_KEY::"}},
            {"Ref": "AWS::NoValue"},
        ]

    dependencies = dependencies_template("production", include_qdrant=False)["Resources"]
    service = dependencies["DataService"]["Properties"]
    assert service["ServiceName"] == "production-dependencies"
    assert {alias["DiscoveryName"] for alias in service["ServiceConnectConfiguration"]["Services"]} == {
        "rabbitmq", "redis"
    }
    assert "QdrantIngress" not in dependencies


def test_aws_passes_payload_as_a_json_file(monkeypatch):
    payload = {"family": "staging-booking-api", "containerDefinitions": [{"name": "app"}]}
    seen_files = []

    def fake_shell(argv, *, capture):
        assert capture
        assert argv[:3] == ["aws", "ecs", "register-task-definition"]
        assert argv[-2] == "--cli-input-json"
        assert argv[-1].startswith("file://")
        payload_file = Path(argv[-1].removeprefix("file://"))
        assert json.loads(payload_file.read_text(encoding="utf-8")) == payload
        seen_files.append(payload_file)
        return '{"taskDefinition":{"family":"staging-booking-api"}}'

    monkeypatch.setattr(release, "sh", fake_shell)
    assert release.aws("ecs", "register-task-definition", payload=payload) == {
        "taskDefinition": {"family": "staging-booking-api"}
    }
    assert len(seen_files) == 1
    assert not seen_files[0].exists()


def test_google_oauth_uses_secret_references_and_keeps_other_settings():
    arn = "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:oauth-Ab1234"
    base_url = "https://staging.example.test"
    database_url = {"name": "DATABASE_URL", "valueFrom": "database-secret"}
    app_env = {"name": "APP_ENV", "value": "staging"}
    container = {"environment": [app_env], "secrets": [database_url]}

    assert release.configure_google_oauth(container, arn, base_url)
    assert container["environment"] == [
        app_env,
        {
            "name": "GOOGLE_OAUTH_REDIRECT_URI",
            "value": base_url + "/api/v1/auth/google/callback",
        },
    ]
    assert container["secrets"] == [
        database_url,
        {"name": "GOOGLE_OAUTH_CLIENT_ID", "valueFrom": f"{arn}:GOOGLE_OAUTH_CLIENT_ID::"},
        {"name": "GOOGLE_OAUTH_CLIENT_SECRET", "valueFrom": f"{arn}:GOOGLE_OAUTH_CLIENT_SECRET::"},
        {
            "name": "GOOGLE_TOKEN_ENCRYPTION_KEY",
            "valueFrom": f"{arn}:GOOGLE_TOKEN_ENCRYPTION_KEY::",
        },
    ]
    assert not release.configure_google_oauth(container, arn, base_url)


def test_failed_migration_blocks_all_service_updates(monkeypatch, tmp_path):
    monkeypatch.setenv("ECS_CLUSTER", "chatbot-staging")
    monkeypatch.setenv("ECS_SMOKE_BASE_URL", "https://staging.example.test")
    monkeypatch.setattr(release, "PREVIOUS", tmp_path / "previous.json")
    monkeypatch.setattr(
        release, "deployment_images", lambda: {image: image for image in release.IMAGES}
    )
    monkeypatch.setattr(
        release,
        "describe_services",
        lambda _cluster, names: {
            name: {
                "serviceName": name,
                "taskDefinition": f"{name}:1",
                "desiredCount": 1,
                "deploymentController": {"type": "ECS"},
                "deploymentConfiguration": {
                    "deploymentCircuitBreaker": {"enable": True, "rollback": True}
                },
                "networkConfiguration": {
                    "awsvpcConfiguration": {"subnets": ["subnet-1"]}
                },
            }
            for name in names
        },
    )
    monkeypatch.setattr(
        release, "describe_task_definition", lambda _arn: {"containerDefinitions": [{}]}
    )
    mutations = []
    monkeypatch.setattr(release, "aws", lambda *args: mutations.append(args))

    def fail_migration(_cluster, _service, _template, _commands):
        raise RuntimeError("migration failed")

    monkeypatch.setattr(release, "migrate", fail_migration)
    with pytest.raises(RuntimeError, match="migration failed"):
        release.deploy()

    assert not mutations
    previous = json.loads(release.PREVIOUS.read_text(encoding="utf-8"))
    assert previous["services"].keys() == release.WORKLOADS.keys()


def test_stable_waiter_does_not_treat_ecs_rollback_as_success(monkeypatch):
    calls = []
    monkeypatch.setattr(release, "aws", lambda *args: calls.append(args))
    monkeypatch.setattr(
        release,
        "describe_services",
        lambda _cluster, _revisions: {
            "booking-api": {
                "taskDefinition": "booking-api:1",
                "desiredCount": 1,
                "runningCount": 1,
                "deployments": [
                    {
                        "status": "PRIMARY",
                        "taskDefinition": "booking-api:1",
                        "rolloutState": "COMPLETED",
                    }
                ],
            }
        },
    )
    with pytest.raises(RuntimeError, match="did not stabilize on booking-api:2"):
        release.verify_rollout("staging", {"booking-api": "booking-api:2"})

    assert calls == [
        (
            "ecs",
            "wait",
            "services-stable",
            "--cluster",
            "staging",
            "--services",
            "booking-api",
        )
    ]


def test_rollout_waits_for_completed_state_after_stable_waiter(monkeypatch):
    monkeypatch.setattr(release, "aws", lambda *_: None)
    states = iter(("IN_PROGRESS", "COMPLETED"))
    delays = []

    def describe(_cluster, _names):
        return {
            "booking-api": {
                "taskDefinition": "booking-api:3",
                "desiredCount": 1,
                "runningCount": 1,
                "deployments": [{
                    "status": "PRIMARY",
                    "taskDefinition": "booking-api:3",
                    "rolloutState": next(states),
                }],
            }
        }

    monkeypatch.setattr(release, "describe_services", describe)
    monkeypatch.setattr(release.time, "sleep", delays.append)
    release.verify_rollout("staging", {"booking-api": "booking-api:3"})
    assert len(delays) == 1


def test_failed_image_scan_never_pushes_image_or_emits_release(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "MANIFEST", tmp_path / "release.json")
    monkeypatch.setattr(
        release,
        "release_coordinates",
        lambda: (
            "a" * 40,
            "123456789012.dkr.ecr.ap-southeast-1.amazonaws.com",
            "chatbot",
        ),
    )
    monkeypatch.setattr(
        release, "IMAGES", {"booking-service": "services/booking-service/Dockerfile"}
    )
    monkeypatch.setattr(release, "tagged_digest", lambda *_: None)
    calls = []

    def fake_shell(argv, **_kwargs):
        calls.append(argv[:2])
        if argv[0] == "trivy":
            raise RuntimeError("critical vulnerability detected")
        return ""

    monkeypatch.setattr(release, "sh", fake_shell)
    with pytest.raises(RuntimeError, match="critical vulnerability"):
        release.publish()

    assert ["docker", "build"] in calls
    assert ["docker", "push"] not in calls
    assert not release.MANIFEST.exists()


def test_staging_and_production_reject_mismatched_release_artifact(
    monkeypatch, tmp_path
):
    registry = "123456789012.dkr.ecr.ap-southeast-1.amazonaws.com"
    manifest = tmp_path / "release.json"
    monkeypatch.setattr(release, "MANIFEST", manifest)
    monkeypatch.setattr(
        release, "release_coordinates", lambda: ("a" * 40, registry, "chatbot")
    )
    data = {
        "commit": "a" * 40,
        "images": {
            name: f"{registry}/chatbot/{name}@sha256:{'b' * 64}"
            for name in release.IMAGES
        },
    }
    release.write_json(manifest, data)
    assert release.deployment_images() == data["images"]

    data["images"]["booking-service"] = (
        f"{registry}/chatbot/ticket-service@sha256:{'b' * 64}"
    )
    release.write_json(manifest, data)
    with pytest.raises(
        RuntimeError, match="Unexpected image reference for booking-service"
    ):
        release.deployment_images()
