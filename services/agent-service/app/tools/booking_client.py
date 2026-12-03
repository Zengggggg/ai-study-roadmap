from assistant_contracts import MessageEnvelope


def booking_command(envelope: MessageEnvelope, action: dict) -> MessageEnvelope:
    return envelope.model_copy(update={"type": "booking.create.requested", "payload": action})
