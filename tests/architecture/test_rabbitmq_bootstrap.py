import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_rabbitmq_definitions_provision_application_user() -> None:
    definitions = json.loads(
        (ROOT / "infrastructure/rabbitmq/definitions.json").read_text(encoding="utf-8")
    )

    assert definitions["users"] == [
        {
            "name": "app",
            "password_hash": "__RABBITMQ_PASSWORD_HASH__",
            "hashing_algorithm": "rabbit_password_hashing_sha256",
            "tags": ["management"],
        }
    ]
    assert definitions["permissions"] == [
        {"user": "app", "vhost": "app", "configure": ".*", "write": ".*", "read": ".*"}
    ]


def test_rabbitmq_bootstrap_uses_runtime_password_and_authenticated_healthcheck() -> None:
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    config = (ROOT / "infrastructure/rabbitmq/rabbitmq.conf").read_text(encoding="utf-8")
    bootstrap = (ROOT / "infrastructure/rabbitmq/bootstrap-rabbitmq.sh").read_text(
        encoding="utf-8"
    )

    assert "definitions.template.json" in compose
    assert "authenticate_user app" in compose
    assert "management.load_definitions = /tmp/rabbitmq-definitions.json" in config
    assert 'hash_password "$RABBITMQ_DEFAULT_PASS"' in bootstrap


def test_consumers_do_not_redeclare_preprovisioned_queue_arguments() -> None:
    messaging = (
        ROOT / "packages/platform/src/assistant_platform/messaging.py"
    ).read_text(encoding="utf-8")

    assert "declare_queue(queue_name, passive=True)" in messaging
