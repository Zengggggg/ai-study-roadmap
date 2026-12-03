from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHAT_SCRIPT = ROOT / "frontend" / "src" / "legacy" / "chat.js"
CONVERSATION_COMMANDS = (
    ROOT
    / "services"
    / "conversation-service"
    / "app"
    / "application"
    / "commands"
    / "conversations.py"
)
AGENT_COMMANDS = (
    ROOT
    / "services"
    / "agent-service"
    / "app"
    / "application"
    / "commands"
    / "runs.py"
)


def test_approval_keeps_the_sse_cursor_for_resume() -> None:
    source = CHAT_SCRIPT.read_text(encoding="utf-8")

    assert "approval: { ...payload.approval, last_event_id: lastEventId }" in source
    assert "Number(approval.last_event_id) || 0" in source


def test_approval_decision_and_resume_are_serialized() -> None:
    conversation_source = CONVERSATION_COMMANDS.read_text(encoding="utf-8")
    agent_source = AGENT_COMMANDS.read_text(encoding="utf-8")

    assert ".with_for_update()" in conversation_source
    assert "with_for_update=True" in agent_source
    assert 'execution.status != "waiting_approval"' in agent_source
