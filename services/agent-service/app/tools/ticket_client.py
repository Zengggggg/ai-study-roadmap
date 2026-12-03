from assistant_contracts import MessageEnvelope


def ticket_command(envelope: MessageEnvelope, action: dict) -> MessageEnvelope:
    return envelope.model_copy(update={"type": "ticket.create.requested", "payload": action})
