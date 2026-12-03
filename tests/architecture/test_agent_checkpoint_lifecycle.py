from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_agent_worker_initializes_checkpoint_workflow_once() -> None:
    worker = (ROOT / "services/agent-service/app/worker.py").read_text(encoding="utf-8")
    commands = (
        ROOT / "services/agent-service/app/application/commands/runs.py"
    ).read_text(encoding="utf-8")

    assert "async with checkpointed_workflow() as workflow:" in worker
    assert "await handle(message, workflow)" in worker
    assert "async with checkpointed_workflow()" not in commands


def test_checkpoint_setup_is_serialized_across_worker_replicas() -> None:
    checkpoints = (
        ROOT / "services/agent-service/app/graph/checkpoints.py"
    ).read_text(encoding="utf-8")

    assert "pg_advisory_lock" in checkpoints
    assert "pg_advisory_unlock" in checkpoints
    assert "await saver.setup()" in checkpoints
