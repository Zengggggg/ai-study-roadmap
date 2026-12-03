from app.domain.entities import TicketStatus
from app.domain.policies import can_transition


def test_terminal_ticket_cannot_be_reopened() -> None:
    assert can_transition(TicketStatus.OPEN, TicketStatus.IN_PROGRESS)
    assert not can_transition(TicketStatus.RESOLVED, TicketStatus.OPEN)
