import pytest

from app.parser.client import FakeLLMClient


def test_fake_client_returns_in_order_and_records_calls() -> None:
    fake = FakeLLMClient([{"a": 1}, {"b": 2}])
    kwargs = {"system": "s", "user": "u", "tool_name": "t", "json_schema": {}}
    assert fake.complete_structured(**kwargs) == {"a": 1}
    assert fake.complete_structured(**kwargs) == {"b": 2}
    assert len(fake.calls) == 2
    with pytest.raises(RuntimeError):
        fake.complete_structured(**kwargs)
