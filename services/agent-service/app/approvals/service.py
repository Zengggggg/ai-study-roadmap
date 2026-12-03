from uuid import uuid4


def create_intent(action: dict) -> dict:
    if action["type"] == "ticket.create.requested":
        title = "Xác nhận tạo ticket"
        summary = [
            {"label": "Tiêu đề", "value": action["title"]},
            {"label": "Mô tả sự cố", "value": action["description"]},
        ]
    else:
        title = "Xác nhận đặt phòng"
        summary = [
            {"label": "Phòng", "value": action["resource_id"]},
            {"label": "Bắt đầu", "value": action["starts_at"], "type": "datetime"},
            {"label": "Kết thúc", "value": action["ends_at"], "type": "datetime"},
        ]
    return {
        "approval_id": str(uuid4()),
        "action": action,
        "status": "pending",
        "title": title,
        "summary": summary,
    }
