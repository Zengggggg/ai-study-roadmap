import pytest
from pydantic import ValidationError

from app.api.schemas import DecisionCreate


def test_approval_decision_is_closed_set() -> None:
    assert DecisionCreate(decision="approved").decision == "approved"
    with pytest.raises(ValidationError):
        DecisionCreate(decision="maybe")
