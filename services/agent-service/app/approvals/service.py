from uuid import uuid4


def create_intent(action: dict) -> dict:
    return {"approval_id": str(uuid4()), "action": action, "status": "pending"}
