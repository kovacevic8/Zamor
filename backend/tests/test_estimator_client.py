"""The provider boundary of the AI load estimator (`app.parser.estimator.client`): the request
builder, the answer parsing, the fake, stub and unavailable clients, and the Anthropic client
with the SDK call replaced. No test here makes a network call or needs an API key."""

import json
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine.ai_profile import check_sample
from app.parser.estimator.client import (
    STOP_OK,
    STUB_TEST_CELLS,
    AnthropicEstimatorClient,
    EstimatorClientError,
    EstimatorResponse,
    FakeEstimatorClient,
    StubEstimatorClient,
    UnavailableEstimatorClient,
    build_estimator_request_kwargs,
    extract_activity,
    extract_json_text,
    usage_counts,
)
from app.parser.estimator.prompt import (
    build_system_prompt,
    build_user_message,
    sample_json_schema,
)
from app.parser.estimator.service import expected_dose
from app.schemas.ai_estimate import EstimatorSample
from app.schemas.common import Intensity
from tests.ai_estimator_helpers import default_cells, make_descriptor, make_payload

SCHEMA: dict[str, Any] = {"type": "object", "properties": {}, "required": []}


def text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


# --- request builder -----------------------------------------------------------------------------


def _kwargs(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "model": "claude-test-model",
        "effort": "medium",
        "max_tokens": 4000,
        "system": "the rulebook",
        "user": "the activity",
        "json_schema": SCHEMA,
    }
    base.update(overrides)
    return build_estimator_request_kwargs(**base)


def test_request_has_no_tools_and_no_sampling_parameters() -> None:
    kwargs = _kwargs()
    for forbidden in ("tools", "tool_choice", "temperature", "top_p", "top_k"):
        assert forbidden not in kwargs
    assert set(kwargs) == {"model", "max_tokens", "system", "messages", "thinking", "output_config"}
    assert kwargs["thinking"] != {"type": "disabled"}


def test_request_uses_output_config_with_effort_and_a_json_schema_format() -> None:
    schema = {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]}
    kwargs = _kwargs(effort="high", json_schema=schema, model="some-model", max_tokens=1234)
    assert kwargs["output_config"] == {
        "effort": "high",
        "format": {"type": "json_schema", "schema": schema},
    }
    assert kwargs["model"] == "some-model"
    assert kwargs["max_tokens"] == 1234
    assert kwargs["messages"] == [{"role": "user", "content": "the activity"}]


def test_request_has_one_cache_breakpoint_on_the_system_block() -> None:
    kwargs = _kwargs()
    assert kwargs["system"] == [
        {"type": "text", "text": "the rulebook", "cache_control": {"type": "ephemeral"}}
    ]
    assert json.dumps(kwargs).count("cache_control") == 1


def test_request_builder_is_pure() -> None:
    assert _kwargs() == _kwargs()


def test_request_for_a_real_activity_carries_the_prompt_unchanged(kb: KnowledgeBase) -> None:
    system = build_system_prompt(kb)
    user = build_user_message(make_descriptor(), kb)
    schema = sample_json_schema(kb)
    kwargs = _kwargs(system=system, user=user, json_schema=schema)
    assert kwargs["system"][0]["text"] == system
    assert kwargs["messages"][0]["content"] == user
    assert kwargs["output_config"]["format"]["schema"] == schema


# --- answer parsing ------------------------------------------------------------------------------


def test_extract_json_text_reads_the_first_text_block() -> None:
    content = [
        SimpleNamespace(type="thinking", thinking="..."),
        text_block('{"a": 1}'),
        text_block('{"b": 2}'),
    ]
    assert extract_json_text(content) == {"a": 1}


def test_extract_json_text_invalid_json() -> None:
    with pytest.raises(EstimatorClientError) as raised:
        extract_json_text([text_block("not json")])
    assert raised.value.code == "invalid_json"
    with pytest.raises(EstimatorClientError) as raised:
        extract_json_text([text_block('{"a": 1')])
    assert raised.value.code == "invalid_json"


@pytest.mark.parametrize("text", ["[1, 2]", '"a string"', "3", "null", "true"])
def test_extract_json_text_refuses_json_that_is_not_an_object(text: str) -> None:
    with pytest.raises(EstimatorClientError) as raised:
        extract_json_text([text_block(text)])
    assert raised.value.code == "invalid_json"


def test_extract_json_text_without_a_text_block() -> None:
    for content in (
        [],
        [SimpleNamespace(type="thinking", thinking="...")],
        [SimpleNamespace(type="tool_use", input={"a": 1})],
        [SimpleNamespace(type="text", text=None)],
    ):
        with pytest.raises(EstimatorClientError) as raised:
            extract_json_text(content)
        assert raised.value.code == "no_text_block"


def test_usage_counts_keeps_the_integer_token_fields() -> None:
    usage = SimpleNamespace(
        input_tokens=120,
        output_tokens=45,
        cache_read_input_tokens=3000,
        cache_creation_input_tokens=0,
        service_tier="standard",
        server_tool_use=None,
    )
    assert usage_counts(usage) == {
        "input_tokens": 120,
        "output_tokens": 45,
        "cache_read_input_tokens": 3000,
        "cache_creation_input_tokens": 0,
    }


def test_usage_counts_leaves_out_missing_fields() -> None:
    assert usage_counts(None) == {}
    assert usage_counts(object()) == {}
    assert usage_counts(
        SimpleNamespace(input_tokens=7, output_tokens=None, cache_read_input_tokens="12")
    ) == {"input_tokens": 7}


def test_extract_activity_reads_the_object_between_the_tags(kb: KnowledgeBase) -> None:
    descriptor = make_descriptor(name="sled push")
    activity = extract_activity(build_user_message(descriptor, kb))
    assert activity["name"] == "sled push"
    assert activity["base_units"] == 30.0
    assert extract_activity("no tags here") == {}
    assert extract_activity("<activity>not json</activity>") == {}
    assert extract_activity("<activity>[1, 2]</activity>") == {}


# --- error and response types --------------------------------------------------------------------


def test_estimator_client_error_carries_a_code_and_usage() -> None:
    error = EstimatorClientError("timeout")
    assert error.code == "timeout"
    assert error.usage == {}
    assert str(error) == "timeout"
    with_usage = EstimatorClientError("stop_refusal", usage={"input_tokens": 3})
    assert with_usage.usage == {"input_tokens": 3}


def test_estimator_response_defaults() -> None:
    response = EstimatorResponse(payload={"a": 1})
    assert response.stop_reason == STOP_OK == "end_turn"
    assert response.usage == {}
    assert response.response_id is None
    assert response.latency_ms is None


# --- fake ----------------------------------------------------------------------------------------


def test_fake_client_returns_queued_answers_in_order_and_records_calls() -> None:
    explicit = EstimatorResponse(payload={"n": 2}, usage={"input_tokens": 50}, response_id="r2")
    client = FakeEstimatorClient([{"n": 1}, explicit])
    client.queue({"n": 3})

    first = client.sample(system="s1", user="u1", json_schema=SCHEMA)
    assert first.payload == {"n": 1}
    assert first.stop_reason == "end_turn"
    assert first.usage == {"input_tokens": 1, "output_tokens": 1}
    assert client.sample(system="s2", user="u2", json_schema=SCHEMA) is explicit
    assert client.sample(system="s3", user="u3", json_schema=SCHEMA).payload == {"n": 3}
    assert client.calls == [
        {"system": "s1", "user": "u1", "json_schema": SCHEMA},
        {"system": "s2", "user": "u2", "json_schema": SCHEMA},
        {"system": "s3", "user": "u3", "json_schema": SCHEMA},
    ]


def test_fake_client_raises_a_queued_error_and_goes_on() -> None:
    error = EstimatorClientError("rate_limited", usage={"input_tokens": 9})
    client = FakeEstimatorClient([error, {"n": 1}])
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value is error
    assert client.sample(system="s", user="u", json_schema=SCHEMA).payload == {"n": 1}
    assert len(client.calls) == 2


def test_fake_client_with_an_empty_queue_raises_and_still_records_the_call() -> None:
    client = FakeEstimatorClient()
    with pytest.raises(RuntimeError):
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert len(client.calls) == 1


def test_fake_client_model_and_effort() -> None:
    assert (FakeEstimatorClient().model, FakeEstimatorClient().effort) == (
        "fake-estimator",
        "medium",
    )
    custom = FakeEstimatorClient(model="m", effort="low")
    assert (custom.model, custom.effort) == ("m", "low")


def test_fake_client_does_not_share_the_callers_list() -> None:
    queued: list[dict[str, Any]] = [{"n": 1}]
    client = FakeEstimatorClient(queued)
    client.sample(system="s", user="u", json_schema=SCHEMA)
    assert queued == [{"n": 1}]


# --- stub ----------------------------------------------------------------------------------------


def test_stub_client_answers_cannot_estimate_by_default(kb: KnowledgeBase) -> None:
    client = StubEstimatorClient()
    assert client.test_profile is False
    descriptor = make_descriptor(base_units=42.0, minutes=42.0, intensity="high")
    response = client.sample(
        system=build_system_prompt(kb),
        user=build_user_message(descriptor, kb),
        json_schema=sample_json_schema(kb),
    )
    assert response.stop_reason == "end_turn"
    payload = response.payload
    assert payload["cannot_estimate"] is True
    assert payload["regions"] == []
    assert payload["structures"] == []
    assert payload["model_values"] == []
    assert payload["ranked_regions"] == []
    assert payload["stated_inputs"]["base_units"] == 42.0
    assert payload["stated_inputs"]["intensity"] == "high"
    sample = EstimatorSample.model_validate(payload)
    result = check_sample(sample, kb, expected_dose(descriptor))
    assert result.valid is True
    assert result.cannot_estimate is True
    assert result.cells == {}


def test_stub_client_is_deterministic(kb: KnowledgeBase) -> None:
    user = build_user_message(make_descriptor(), kb)
    for client in (StubEstimatorClient(), StubEstimatorClient(test_profile=True)):
        first = client.sample(system="s", user=user, json_schema=SCHEMA)
        second = client.sample(system="s", user=user, json_schema=SCHEMA)
        assert first == second


def test_stub_test_cells_exist_in_the_knowledge_base(kb: KnowledgeBase) -> None:
    for region, load_type, level in STUB_TEST_CELLS:
        assert region in kb.body_regions
        assert load_type in kb.load_types
        assert 1 <= level <= 5


@pytest.mark.parametrize(
    "fields",
    [
        {"base_unit": "minutes", "base_units": 30.0, "minutes": 30.0},
        {"base_unit": "minutes", "base_units": 7.5, "minutes": 7.5},
        {"base_unit": "minutes", "base_units": 180.0, "minutes": 180.0},
        {"base_unit": "reps", "base_units": 36.0, "minutes": None, "sets": 3, "reps": 12},
        {"base_unit": "reps", "base_units": 1.0, "minutes": None, "sets": 1, "reps": 1},
        {
            "base_unit": "count",
            "base_units": 80.0,
            "minutes": None,
            "count": 80,
            "count_unit": "throws",
        },
        {
            "base_unit": "count",
            "base_units": 250.0,
            "minutes": 20.0,
            "count": 250,
            "count_unit": "jumps",
        },
    ],
)
@pytest.mark.parametrize("intensity", list(Intensity))
def test_stub_test_profile_passes_every_check(
    kb: KnowledgeBase, fields: dict[str, Any], intensity: Intensity
) -> None:
    descriptor = make_descriptor(intensity=intensity.value, **fields)
    response = StubEstimatorClient(test_profile=True).sample(
        system=build_system_prompt(kb),
        user=build_user_message(descriptor, kb),
        json_schema=sample_json_schema(kb),
    )
    sample = EstimatorSample.model_validate(response.payload)
    assert sample.cannot_estimate is False
    result = check_sample(sample, kb, expected_dose(descriptor))
    assert result.valid is True
    assert result.arithmetic_mismatches == 0
    assert result.clamps == 0
    assert result.events == ()
    assert result.cells == {
        (region, load_type): (level, "expert") for region, load_type, level in STUB_TEST_CELLS
    }
    assert result.unit_scale_class == "low"


# --- unavailable ---------------------------------------------------------------------------------


def test_unavailable_client_raises_not_configured() -> None:
    client = UnavailableEstimatorClient()
    for _ in range(2):
        with pytest.raises(EstimatorClientError) as raised:
            client.sample(system="s", user="u", json_schema=SCHEMA)
        assert raised.value.code == "not_configured"
        assert raised.value.usage == {}
    assert client.model == "unavailable"


# --- Anthropic client, SDK call replaced ---------------------------------------------------------

REQUEST: Any = SimpleNamespace(method="POST", url="https://api.anthropic.invalid/v1/messages")
"""Stands in for the SDK's HTTP request object: its error classes only keep a reference."""


class _Messages:
    """Stands in for `anthropic.Anthropic().messages`: records the call, never opens a socket."""

    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _client(monkeypatch: pytest.MonkeyPatch, outcome: Any) -> tuple[AnthropicEstimatorClient, Any]:
    client = AnthropicEstimatorClient(
        api_key="test-key-not-real", model="claude-test-model", effort="low", max_tokens=2000
    )
    messages = _Messages(outcome)
    monkeypatch.setattr(client, "_client", SimpleNamespace(messages=messages))
    return client, messages


def _response(
    *, stop_reason: str = "end_turn", content: list[Any] | None = None, usage: Any = None
) -> SimpleNamespace:
    return SimpleNamespace(
        id="msg_test_1",
        stop_reason=stop_reason,
        content=content if content is not None else [text_block('{"ok": true}')],
        usage=usage
        if usage is not None
        else SimpleNamespace(
            input_tokens=100,
            output_tokens=20,
            cache_read_input_tokens=900,
            cache_creation_input_tokens=None,
        ),
    )


def _status_error(cls: type[anthropic.APIStatusError], status: int) -> anthropic.APIStatusError:
    response: Any = SimpleNamespace(request=REQUEST, status_code=status, headers={})
    return cls("provider said no", response=response, body=None)


def test_anthropic_client_returns_the_parsed_answer(
    monkeypatch: pytest.MonkeyPatch, kb: KnowledgeBase
) -> None:
    payload = make_payload(default_cells(kb))
    client, messages = _client(
        monkeypatch,
        _response(
            content=[
                SimpleNamespace(type="thinking", thinking="..."),
                text_block(json.dumps(payload)),
            ]
        ),
    )
    schema = sample_json_schema(kb)
    response = client.sample(system="the rulebook", user="the activity", json_schema=schema)
    assert response.payload == payload
    assert response.stop_reason == "end_turn"
    assert response.usage == {
        "input_tokens": 100,
        "output_tokens": 20,
        "cache_read_input_tokens": 900,
    }
    assert response.response_id == "msg_test_1"
    assert response.latency_ms is not None
    assert response.latency_ms >= 0

    assert len(messages.calls) == 1
    sent = messages.calls[0]
    assert sent == build_estimator_request_kwargs(
        model="claude-test-model",
        effort="low",
        max_tokens=2000,
        system="the rulebook",
        user="the activity",
        json_schema=schema,
    )
    for forbidden in ("tools", "tool_choice", "temperature", "top_p", "top_k"):
        assert forbidden not in sent


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens", "pause_turn", "tool_use"])
def test_anthropic_client_refuses_any_other_stop_reason_and_carries_usage(
    monkeypatch: pytest.MonkeyPatch, stop_reason: str
) -> None:
    client, messages = _client(monkeypatch, _response(stop_reason=stop_reason))
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value.code == f"stop_{stop_reason}"
    assert raised.value.usage == {
        "input_tokens": 100,
        "output_tokens": 20,
        "cache_read_input_tokens": 900,
    }
    assert len(messages.calls) == 1


def test_anthropic_client_invalid_json_carries_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(monkeypatch, _response(content=[text_block("{not json")]))
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value.code == "invalid_json"
    assert raised.value.usage["input_tokens"] == 100


def test_anthropic_client_without_a_text_block(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(
        monkeypatch, _response(content=[SimpleNamespace(type="thinking", thinking="...")])
    )
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value.code == "no_text_block"
    assert raised.value.usage["output_tokens"] == 20


def test_anthropic_client_maps_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    client, messages = _client(monkeypatch, anthropic.APITimeoutError(request=REQUEST))
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value.code == "timeout"
    assert raised.value.usage == {}
    assert len(messages.calls) == 1


def test_anthropic_client_maps_a_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(monkeypatch, _status_error(anthropic.RateLimitError, 429))
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value.code == "rate_limited"


@pytest.mark.parametrize(
    ("cls", "status"),
    [
        (anthropic.BadRequestError, 400),
        (anthropic.AuthenticationError, 401),
        (anthropic.PermissionDeniedError, 403),
        (anthropic.NotFoundError, 404),
        (anthropic.InternalServerError, 500),
        (anthropic.InternalServerError, 529),
        (anthropic.APIStatusError, 418),
    ],
)
def test_anthropic_client_maps_status_errors(
    monkeypatch: pytest.MonkeyPatch, cls: type[anthropic.APIStatusError], status: int
) -> None:
    client, _ = _client(monkeypatch, _status_error(cls, status))
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value.code == f"http_{status}"
    # A stable code only: the provider's message is not carried along.
    assert "provider said no" not in str(raised.value)


def test_anthropic_client_maps_a_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(monkeypatch, anthropic.APIConnectionError(request=REQUEST))
    with pytest.raises(EstimatorClientError) as raised:
        client.sample(system="s", user="u", json_schema=SCHEMA)
    assert raised.value.code == "request_failed"


def test_anthropic_client_keeps_its_configuration() -> None:
    client = AnthropicEstimatorClient(api_key="test-key-not-real", model="m", effort="high")
    assert (client.model, client.effort, client.max_tokens) == ("m", "high", 16000)
