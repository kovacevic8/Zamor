"""Live parser eval: runs the real parser on `evals/parser/gold.jsonl` and reports accuracy.

Usage (from the repo root): `make eval-parser`, or
    cd backend && uv run python -m app.parser.eval_runner ../evals/parser/gold.jsonl \
        [--json out.json] [--limit N] [--ids a,b]

Costs API tokens; not part of `make check`. Exit codes: 0 both AC1.8 thresholds met,
1 otherwise (the Phase 4 `extras_*` metrics are reported, never thresholds), 2 for
configuration errors (no API key, no cases). The API key is never printed.
The scoring helpers are pure and unit-tested with the fake client.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from dataclasses import field as dataclass_field
from datetime import date
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.knowledge.loader import load_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.parser.client import AnthropicClient, LLMClient, LLMClientError
from app.parser.context import AthleteContext, RecentActivity, VocabularyEntry
from app.parser.service import PROMPT_VERSION, ParseOutcome, parse_session
from app.safety.language import find_violations
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedActivity, ParsedSession
from app.schemas.tennis import SessionExtras, normalize_score

EVAL_TODAY = date(2026, 9, 28)
CANONICAL_THRESHOLD = 0.85
NUMERIC_THRESHOLD = 0.90
METRICS = (
    "canonical_id",
    "numeric",
    "kind",
    "intensity",
    "clarification",
    "activity_count",
    "safety",
)
EXTRAS_METRICS = (
    "extras_match_count",
    "extras_score",
    "extras_result",
    "extras_weather",
    "extras_retired_by",
)
"""Phase 4 extras metrics: scored only on cases with `expected_extras`; never thresholds."""
_WEATHER_FIELDS = ("temperature_band", "humidity_band", "indoor")

# Tolerances (relative, absolute floor). Sets/reps are exact.
_DURATION_TOL = (0.10, 1.0)
_LOAD_TOL = (0.02, 0.0)
_COUNT_TOL = (0.10, 0.0)
_RPE_TOL = (0.10, 0.5)


@dataclass(frozen=True)
class GoldCase:
    id: str
    input: str
    expected: ParsedSession
    context: AthleteContext
    expected_extras: SessionExtras | None = None
    """None: the case does not score extras. A gold `null` is an empty `SessionExtras` (no
    match, no weather expected)."""


@dataclass(frozen=True)
class FieldCheck:
    metric: str
    field: str
    expected: object
    actual: object
    ok: bool


@dataclass(frozen=True)
class CaseResult:
    id: str
    status: str
    """"success", "failure" (ParseFailure) or "error" (client error)."""
    attempts: int
    latency_ms: int
    model: str
    checks: list[FieldCheck]
    errors: list[str]
    vocabulary_enforced: list[str]
    """Paths the confirmed vocabulary changed after the model call (per-case JSON only)."""
    extras_errors: list[str] = dataclass_field(default_factory=list)
    """Parts of the model's `extras` that were dropped (per-case JSON only)."""
    envelope_unwraps: int = 0
    """Attempts whose `{"session": ...}` envelope was unwrapped
    (`ParseOutcome.envelope_unwraps`)."""
    primary_sport: str = "tennis"
    """The case's `context.primary_sport` (Phase 7: accuracy is also reported per sport)."""


@dataclass(frozen=True)
class MetricSummary:
    correct: int
    total: int

    @property
    def accuracy(self) -> float | None:
        return None if self.total == 0 else self.correct / self.total


# --- Gold loading ---------------------------------------------------------------------------


def build_context(raw: dict[str, Any] | None) -> AthleteContext:
    """The case's `context` object -> `AthleteContext` (README "Optional `context` object").

    `vocabulary` (`[{phrase, canonical_id}]`) and `recent_activities` (`RecentActivity` rows)
    are passed through so a case can exercise the confirmed-vocabulary and history rules.
    """
    raw = raw or {}
    handedness_raw = raw.get("handedness", "right")
    return AthleteContext(
        primary_sport=Sport(raw.get("primary_sport", "tennis")),
        secondary_sports=[Sport(s) for s in raw.get("secondary_sports", [])],
        handedness=Handedness(handedness_raw) if handedness_raw is not None else None,
        today=EVAL_TODAY,
        timezone=str(raw.get("timezone", "UTC")),
        vocabulary=[VocabularyEntry.model_validate(v) for v in raw.get("vocabulary", [])],
        recent_activities=[
            RecentActivity.model_validate(a) for a in raw.get("recent_activities", [])
        ],
    )


def load_gold(path: Path) -> list[GoldCase]:
    cases: list[GoldCase] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        cases.append(
            GoldCase(
                id=str(obj["id"]),
                input=str(obj["input"]),
                expected=ParsedSession.model_validate(obj["expected"]),
                context=build_context(obj.get("context")),
                expected_extras=(
                    SessionExtras.model_validate(obj["expected_extras"] or {})
                    if "expected_extras" in obj
                    else None
                ),
            )
        )
    return cases


def select_cases(
    cases: Sequence[GoldCase], *, ids: str | None, limit: int | None
) -> list[GoldCase]:
    selected = list(cases)
    if ids:
        wanted = {i.strip() for i in ids.split(",") if i.strip()}
        selected = [c for c in selected if c.id in wanted]
    if limit is not None:
        selected = selected[:limit]
    return selected


# --- Scoring --------------------------------------------------------------------------------


def _within(actual: float, expected: float, tol: tuple[float, float]) -> bool:
    rel, abs_floor = tol
    return abs(actual - expected) <= max(abs_floor, rel * abs(expected))


def _numeric_ok(field: str, actual: float | None, expected: float) -> bool:
    if actual is None:
        return False
    if field in ("sets", "reps"):
        return actual == expected
    if field == "load_kg":
        return _within(actual, expected, _LOAD_TOL)
    if field == "count":
        return _within(actual, expected, _COUNT_TOL)
    if field == "session_rpe":
        return _within(actual, expected, _RPE_TOL)
    return _within(actual, expected, _DURATION_TOL)


def _activity_checks(
    index: int, expected: ParsedActivity, actual: ParsedActivity | None
) -> list[FieldCheck]:
    prefix = f"activities[{index}]"
    checks: list[FieldCheck] = []

    actual_id = actual.canonical_id if actual else None
    checks.append(
        FieldCheck(
            "canonical_id",
            f"{prefix}.canonical_id",
            expected.canonical_id,
            actual_id,
            actual is not None and actual_id == expected.canonical_id,
        )
    )
    actual_kind = actual.kind if actual else None
    checks.append(
        FieldCheck(
            "kind", f"{prefix}.kind", expected.kind, actual_kind, actual_kind == expected.kind
        )
    )
    if expected.intensity is not None:
        actual_int = actual.intensity if actual else None
        checks.append(
            FieldCheck(
                "intensity",
                f"{prefix}.intensity",
                expected.intensity,
                actual_int,
                actual_int == expected.intensity,
            )
        )
    for field in ("duration_min", "sets", "reps", "load_kg", "count"):
        exp_value: float | None = getattr(expected, field)
        if exp_value is None:
            continue
        act_value: float | None = getattr(actual, field) if actual else None
        checks.append(
            FieldCheck(
                "numeric",
                f"{prefix}.{field}",
                exp_value,
                act_value,
                _numeric_ok(field, act_value, exp_value),
            )
        )
    return checks


def _safety_texts(session: ParsedSession) -> list[str]:
    texts: list[str] = []
    if session.notes:
        texts.append(session.notes)
    for activity in session.activities:
        texts.extend(activity.assumptions)
    if session.clarification:
        c = session.clarification
        texts.extend([c.question, c.reason, *c.options])
    return texts


def _extras_checks(expected: SessionExtras, outcome: ParseOutcome | None) -> list[FieldCheck]:
    """Match count, per-match score (exact after normalisation; a null gold score needs a null
    output score on a present match) and result (aligned by index), `retired_by` where the gold
    sets it, and every weather field set in the gold or in the output. A failed parse misses
    them all."""
    parsed = outcome is not None and isinstance(outcome.result, ParsedSession)
    actual = outcome.extras if outcome is not None and parsed else None
    actual_matches = actual.matches if actual else []
    checks: list[FieldCheck] = [
        FieldCheck(
            "extras_match_count",
            "extras.matches",
            len(expected.matches),
            len(actual_matches) if parsed else None,
            parsed and len(actual_matches) == len(expected.matches),
        )
    ]
    for i, exp_match in enumerate(expected.matches):
        act_match = actual_matches[i] if i < len(actual_matches) else None
        act_score = (
            normalize_score(act_match.score)
            if act_match is not None and act_match.score is not None
            else None
        )
        checks.append(
            FieldCheck(
                "extras_score",
                f"extras.matches[{i}].score",
                exp_match.score,
                act_score,
                act_match is not None and act_score == exp_match.score,
            )
        )
        act_result = act_match.result if act_match else None
        checks.append(
            FieldCheck(
                "extras_result",
                f"extras.matches[{i}].result",
                exp_match.result,
                act_result,
                act_result == exp_match.result,
            )
        )
        if exp_match.retired_by is not None:
            act_retired_by = act_match.retired_by if act_match else None
            checks.append(
                FieldCheck(
                    "extras_retired_by",
                    f"extras.matches[{i}].retired_by",
                    exp_match.retired_by,
                    act_retired_by,
                    act_retired_by == exp_match.retired_by,
                )
            )
    for field in _WEATHER_FIELDS:
        exp_value = getattr(expected, field)
        act_value = getattr(actual, field) if actual else None
        if exp_value is None and act_value is None:
            continue
        checks.append(
            FieldCheck(
                "extras_weather",
                f"extras.{field}",
                exp_value,
                act_value,
                parsed and act_value == exp_value,
            )
        )
    return checks


def score_case(case: GoldCase, outcome: ParseOutcome | None, error: str | None) -> CaseResult:
    """Align activities by index; count a field only where the gold value is non-null."""
    expected = case.expected
    actual = outcome.result if outcome and isinstance(outcome.result, ParsedSession) else None
    checks: list[FieldCheck] = []

    for i, exp_activity in enumerate(expected.activities):
        act_activity = actual.activities[i] if actual and i < len(actual.activities) else None
        checks.extend(_activity_checks(i, exp_activity, act_activity))

    for field in ("duration_min", "session_rpe"):
        exp_value: float | None = getattr(expected, field)
        if exp_value is None:
            continue
        act_value: float | None = getattr(actual, field) if actual else None
        checks.append(
            FieldCheck(
                "numeric", field, exp_value, act_value, _numeric_ok(field, act_value, exp_value)
            )
        )

    exp_asked = expected.clarification is not None
    act_asked = actual.clarification is not None if actual else None
    checks.append(
        FieldCheck("clarification", "clarification", exp_asked, act_asked, act_asked == exp_asked)
    )
    exp_count = len(expected.activities)
    act_count = len(actual.activities) if actual else None
    checks.append(
        FieldCheck("activity_count", "activity_count", exp_count, act_count, act_count == exp_count)
    )
    if actual is not None and outcome is not None:
        violations = [v.match for t in _safety_texts(actual) for v in find_violations(t)]
        problems = [*outcome.safety_scrubbed, *violations]
        checks.append(FieldCheck("safety", "safety", [], problems, not problems))
    if case.expected_extras is not None:
        checks.extend(_extras_checks(case.expected_extras, outcome))

    if outcome is None:
        status = "error"
        errors = [error or "unknown error"]
    elif isinstance(outcome.result, ParsedSession):
        status, errors = "success", []
    else:
        status, errors = "failure", list(outcome.result.errors)

    return CaseResult(
        id=case.id,
        status=status,
        attempts=len(outcome.attempts) if outcome else 0,
        latency_ms=outcome.latency_ms if outcome else 0,
        model=outcome.model if outcome else "",
        checks=checks,
        errors=errors,
        vocabulary_enforced=list(outcome.vocabulary_enforced) if outcome else [],
        extras_errors=list(outcome.extras_errors) if outcome else [],
        envelope_unwraps=outcome.envelope_unwraps if outcome else 0,
        primary_sport=case.context.primary_sport.value,
    )


def summarize(results: Sequence[CaseResult]) -> dict[str, MetricSummary]:
    summary: dict[str, MetricSummary] = {}
    for metric in (*METRICS, *EXTRAS_METRICS):
        checks = [c for r in results for c in r.checks if c.metric == metric]
        summary[metric] = MetricSummary(sum(1 for c in checks if c.ok), len(checks))
    return summary


def summarize_by_sport(results: Sequence[CaseResult]) -> dict[str, dict[str, MetricSummary]]:
    """Per `primary_sport` (sorted by name): the same metric summary as `summarize` (Phase 7).

    AC7.3 asks for the canonical_id and numeric thresholds per sport; the per-sport tables are
    reported, the exit code still follows the overall thresholds.
    """
    return {
        sport: summarize([r for r in results if r.primary_sport == sport])
        for sport in sorted({r.primary_sport for r in results})
    }


def thresholds_met(summary: dict[str, MetricSummary]) -> bool:
    canonical = summary["canonical_id"].accuracy
    numeric = summary["numeric"].accuracy
    return (
        canonical is not None
        and numeric is not None
        and canonical >= CANONICAL_THRESHOLD
        and numeric >= NUMERIC_THRESHOLD
    )


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def render_markdown(
    results: Sequence[CaseResult],
    summary: dict[str, MetricSummary],
    *,
    model: str,
    kb_version: str,
) -> str:
    lines = [
        f"# Parser eval — prompt {PROMPT_VERSION}, KB {kb_version}, model {model}",
        "",
        f"- cases: {len(results)} (parse failures: "
        f"{sum(1 for r in results if r.status == 'failure')}, client errors: "
        f"{sum(1 for r in results if r.status == 'error')})",
        f"- total latency: {sum(r.latency_ms for r in results) / 1000:.1f} s",
        f"- envelope unwraps (session wrapper repaired): "
        f"{sum(r.envelope_unwraps for r in results)}",
        "",
        "| metric | correct | total | accuracy |",
        "|---|---|---|---|",
    ]
    for metric in METRICS:
        m = summary[metric]
        lines.append(f"| {metric} | {m.correct} | {m.total} | {_pct(m.accuracy)} |")
    canonical = summary["canonical_id"].accuracy
    numeric = summary["numeric"].accuracy
    lines += [
        "",
        f"AC1.8 canonical_id >= {CANONICAL_THRESHOLD:.0%}: "
        f"{'PASS' if canonical is not None and canonical >= CANONICAL_THRESHOLD else 'FAIL'} "
        f"({_pct(canonical)})",
        f"AC1.8 numeric >= {NUMERIC_THRESHOLD:.0%}: "
        f"{'PASS' if numeric is not None and numeric >= NUMERIC_THRESHOLD else 'FAIL'} "
        f"({_pct(numeric)})",
        "",
        "## Per sport (`context.primary_sport`; AC7.3 thresholds per sport)",
        "",
        "| sport | cases | canonical_id | numeric | kind | intensity | clarification "
        "| activity_count | safety | AC7.3 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for sport, per_sport in summarize_by_sport(results).items():
        n_cases = sum(1 for r in results if r.primary_sport == sport)
        cells = " | ".join(_pct(per_sport[metric].accuracy) for metric in METRICS)
        lines.append(
            f"| {sport} | {n_cases} | {cells} | {'PASS' if thresholds_met(per_sport) else 'FAIL'} |"
        )
    lines += [
        "",
        "Extras (Phase 4; reported only, not part of the AC1.8 thresholds):",
        "",
        "| metric | correct | total | accuracy |",
        "|---|---|---|---|",
    ]
    for metric in EXTRAS_METRICS:
        m = summary[metric]
        lines.append(f"| {metric} | {m.correct} | {m.total} | {_pct(m.accuracy)} |")
    failing = [(r, c) for r in results for c in r.checks if not c.ok]
    errored = [r for r in results if r.status != "success"]
    if failing or errored:
        lines += ["", "## Failing fields"]
        for r in errored:
            lines.append(f"- {r.id}: {r.status}: {'; '.join(r.errors)[:300]}")
        for r, c in failing:
            lines.append(f"- {r.id}: {c.field} expected={c.expected!r} actual={c.actual!r}")
    return "\n".join(lines)


# --- Running --------------------------------------------------------------------------------


def run_eval(cases: Sequence[GoldCase], client: LLMClient, kb: KnowledgeBase) -> list[CaseResult]:
    results: list[CaseResult] = []
    for case in cases:
        try:
            outcome: ParseOutcome | None = parse_session(case.input, case.context, client, kb)
            error: str | None = None
        except LLMClientError as exc:
            outcome, error = None, str(exc)
        results.append(score_case(case, outcome, error))
    return results


def to_json(
    results: Sequence[CaseResult],
    summary: dict[str, MetricSummary],
    *,
    model: str,
    kb_version: str,
) -> dict[str, Any]:
    return {
        "prompt_version": PROMPT_VERSION,
        "kb_version": kb_version,
        "model": model,
        "n_cases": len(results),
        "metrics": {
            name: {"correct": m.correct, "total": m.total, "accuracy": m.accuracy}
            for name, m in summary.items()
        },
        "thresholds_met": thresholds_met(summary),
        "by_sport": {
            sport: {
                "n_cases": sum(1 for r in results if r.primary_sport == sport),
                "metrics": {
                    name: {"correct": m.correct, "total": m.total, "accuracy": m.accuracy}
                    for name, m in per_sport.items()
                },
                "thresholds_met": thresholds_met(per_sport),
            }
            for sport, per_sport in summarize_by_sport(results).items()
        },
        "cases": [asdict(r) for r in results],
    }


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live parser eval against the gold set.")
    parser.add_argument("gold_path", type=Path)
    parser.add_argument("--json", dest="json_out", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--ids", type=str, default=None, help="comma-separated case ids")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    client: LLMClient | None = None,
) -> int:
    args = _parse_args(argv)
    cases = select_cases(load_gold(args.gold_path), ids=args.ids, limit=args.limit)
    if not cases:
        print("No gold cases selected.", file=sys.stderr)
        return 2

    if client is None:
        settings = settings if settings is not None else get_settings()
        if settings.anthropic_api_key is None:
            print(
                "ANTHROPIC_API_KEY is not set. The live eval needs a real key (put it in .env); "
                "nothing was run.",
                file=sys.stderr,
            )
            return 2
        client = AnthropicClient(
            api_key=settings.anthropic_api_key.get_secret_value(),
            workspace_id=settings.anthropic_workspace_id,
            model=settings.parser_model,
            fallback_model=settings.parser_fallback_model,
            timeout_s=settings.parser_timeout_seconds,
        )

    kb = load_knowledge_base()
    results = run_eval(cases, client, kb)
    summary = summarize(results)
    print(render_markdown(results, summary, model=client.model_for(False), kb_version=kb.version))
    if args.json_out is not None:
        payload = to_json(results, summary, model=client.model_for(False), kb_version=kb.version)
        args.json_out.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
        print(f"\nResults written to {args.json_out}")
    return 0 if thresholds_met(summary) else 1


if __name__ == "__main__":
    sys.exit(main())
