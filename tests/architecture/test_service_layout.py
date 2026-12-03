from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICE_NAMES = {
    "identity-service",
    "conversation-service",
    "agent-service",
    "ticket-service",
    "booking-service",
    "knowledge-service",
}


def test_each_service_is_an_independent_build_context() -> None:
    for name in SERVICE_NAMES:
        service = ROOT / "services" / name
        for relative in (
            "app/main.py",
            "app/worker.py",
            "app/api/routes.py",
            "app/api/schemas.py",
            "app/api/dependencies.py",
            "app/domain/entities.py",
            "app/domain/policies.py",
            "app/domain/events.py",
            "app/core/config.py",
            "app/core/exceptions.py",
            "app/infrastructure/db/models.py",
            "app/infrastructure/repositories",
            "app/infrastructure/messaging/consumers.py",
            "app/infrastructure/messaging/inbox.py",
            "app/infrastructure/messaging/outbox.py",
            "migrations",
            "tests",
            "pyproject.toml",
            "uv.lock",
            "Dockerfile",
        ):
            assert (service / relative).exists(), f"{name} is missing {relative}"


def test_agent_service_has_graph_specific_layers() -> None:
    agent = ROOT / "services" / "agent-service" / "app"
    for relative in (
        "graph/state.py",
        "graph/router.py",
        "graph/workflow.py",
        "graph/checkpoints.py",
        "graph/subgraphs/ticket.py",
        "graph/subgraphs/booking.py",
        "graph/subgraphs/faq.py",
        "graph/subgraphs/it_advisor.py",
        "tools/ticket_client.py",
        "tools/booking_client.py",
        "tools/knowledge_client.py",
        "approvals",
        "guardrails",
        "consumers",
        "llm",
    ):
        assert (agent / relative).exists(), f"agent-service is missing {relative}"


def test_compose_does_not_run_legacy_backend() -> None:
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    forbidden = ("backend/Dockerfile", "app.modules", "app.integrations", "*backend")
    assert not any(value in compose for value in forbidden)


def test_legacy_backend_directory_is_removed() -> None:
    assert not (ROOT / "backend").exists()


def test_extracted_services_do_not_import_legacy_modules() -> None:
    forbidden = ("app.modules", "app.agents", "app.integrations")
    for root in (ROOT / "services", ROOT / "gateway" / "app"):
        for path in root.rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            assert not any(value in source for value in forbidden), path

    for manifest in (ROOT / "services").glob("*/service.toml"):
        source = manifest.read_text(encoding="utf-8")
        assert not any(value in source for value in forbidden), manifest
