from app.evaluation.runner import load_dataset
from app.graph.router import classify


def test_business_routes_are_deterministic() -> None:
    assert classify({"content": "Tạo ticket hỗ trợ"})["route"] == "ticket"
    assert classify({"content": "Tôi muốn đặt lịch"})["route"] == "booking"


def test_migrated_evaluation_dataset_is_valid() -> None:
    from app.evaluation.runner import DEFAULT_DATASET

    assert len(load_dataset(DEFAULT_DATASET)) > 0
