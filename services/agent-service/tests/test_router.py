from app.evaluation.runner import load_dataset
from app.graph.router import classify


def test_business_routes_are_deterministic() -> None:
    assert classify({"content": "Tạo ticket hỗ trợ"})["route"] == "ticket"
    assert classify({"content": "Tôi muốn đặt lịch"})["route"] == "booking"
    assert classify({"content": "Tôi muốn đặt phòng họp."})["route"] == "booking"
    assert classify({"content": "Toi muon dat phong hop."})["route"] == "booking"
    assert classify({"content": "Máy tính của tôi không kết nối được VPN."})["route"] == "it_advisor"
    assert classify({"content": "Tôi muốn tạo ticket về lỗi VPN."})["route"] == "ticket"
    assert classify({"content": "Chính sách bảo vệ dữ liệu của FPT là gì?"})["route"] == "faq"
    assert classify({"content": "Xin chào, bạn có thể giúp gì cho tôi?"})["route"] == "primary"


def test_migrated_evaluation_dataset_is_valid() -> None:
    from app.evaluation.runner import DEFAULT_DATASET

    assert len(load_dataset(DEFAULT_DATASET)) > 0
