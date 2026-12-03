from .entities import TicketStatus

ALLOWED_TRANSITIONS = {
    TicketStatus.OPEN: {TicketStatus.IN_PROGRESS, TicketStatus.CANCELLED},
    TicketStatus.IN_PROGRESS: {TicketStatus.RESOLVED, TicketStatus.CANCELLED},
    TicketStatus.RESOLVED: set(),
    TicketStatus.CANCELLED: set(),
}


def can_transition(current: TicketStatus, target: TicketStatus) -> bool:
    return current == target or target in ALLOWED_TRANSITIONS[current]
