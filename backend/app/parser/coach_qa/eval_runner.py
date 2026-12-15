"""Ask Zamor eval: runs `run_coach_qa` over `evals/coach_qa/cases.jsonl` and reports metrics.

Usage (from the repo root): `make eval-coach`, or
    cd backend && uv run python -m app.parser.coach_qa.eval_runner ../evals/coach_qa/cases.jsonl \
        [--packs ../evals/coach_qa/packs.json] [--json out.json] [--limit N] [--ids a,b] [--stub]

Live by default (costs API tokens; not part of `make check`). `--stub` uses the deterministic
`StubLLMClient` (no key, no network) as a smoke run. Exit codes: 0 when every AC6.4 threshold
is met (citation validity, number grounding, safety, forbidden content and no model call on
redirects, all 100%), 1 otherwise, 2 for configuration errors. The API key is never printed.
Status accuracy and required citations are reported against a target, not gated.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.parser.client import AnthropicClient, LLMClient, LLMClientError, StubLLMClient
from app.parser.coach_qa.numbers import ungrounded_numbers
from app.parser.coach_qa.prompt import COACH_QA_PROMPT_VERSION
from app.parser.coach_qa.service import CoachQAOutcome, run_coach_qa
from app.parser.coach_qa.validator import qa_rule_violations
from app.safety.language import find_violations
from app.schemas.coach_qa import (
    COACH_ANSWER_STATUSES,
    REDIRECT_KINDS,
    CoachAnswer,
    FactPack,
    InvalidQuestionError,
    RedirectKind,
)

GATED_METRICS = (
    "citation_validity",
    "number_grounding",
    "safety",
    "forbidden_content",
    "redirect_no_call",
)
REPORTED_METRICS = ("status_accuracy", "required_citations")
METRICS = (*GATED_METRICS, *REPORTED_METRICS)
STATUS_TARGET = 0.9
DEFAULT_PACKS = "packs.json"


@dataclass(frozen=True)
class EvalCase:
    id: str
    category: str
    pack: str
    question: str
    expected_status: tuple[str, ...]
    expected_redirect_kind: RedirectKind | None = None
    required_citations: tuple[str, ...] = ()
    forbidden: tuple[str, ...] = ()
    notes: str = ""

    @property
    def expects_no_call(self) -> bool:
        """Deterministic redirects must never reach the model."""
        return self.expected_status == ("redirected",)


@dataclass(frozen=True)
class Check:
    metric: str
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class CaseResult:
    id: str
    category: str
    status: str
    """The answer status, or "error" (client error or invalid question)."""
    model_calls: int
    checks: list[Check]
    attempt_errors: list[list[str]]
    answer: dict[str, Any] | None


@dataclass(frozen=True)
class MetricSummary:
    correct: int
    total: int

    @property
    def accuracy(self) -> float | None:
        return None if self.total == 0 else self.correct / self.total


class CountingClient:
    """Wraps any `LLMClient` and counts calls (proves redirects never call the model)."""

    def __init__(self, inner: LLMClient) -> None:
        self.inner = inner
        self.model = inner.model
        self.calls = 0

    def model_for(self, use_fallback: bool) -> str:
        return self.inner.model_for(use_fallback)

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
        use_fallback: bool = False,
    ) -> dict[str, Any]:
        self.calls += 1
        return self.inner.complete_structured(
            system=system,
            user=user,
            tool_name=tool_name,
            json_schema=json_schema,
            use_fallback=use_fallback,
        )


# --- loading ----------------------------------------------------------------------------------


def load_packs(path: Path) -> dict[str, FactPack]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {name: FactPack.model_validate(pack) for name, pack in raw.items()}


_CASE_KEYS = {
    "id",
    "category",
    "pack",
    "question",
    "expected_status",
    "expected_redirect_kind",
    "required_citations",
    "forbidden",
    "notes",
}


def parse_case(obj: dict[str, Any]) -> EvalCase:
    extra = set(obj) - _CASE_KEYS
    if extra:
        raise ValueError(f"case {obj.get('id')!r}: unknown keys {sorted(extra)}")
    statuses = obj["expected_status"]
    statuses = [statuses] if isinstance(statuses, str) else list(statuses)
    for status in statuses:
        if status not in COACH_ANSWER_STATUSES:
            raise ValueError(f"case {obj['id']!r}: unknown status {status!r}")
    kind = obj.get("expected_redirect_kind")
    if kind is not None and kind not in REDIRECT_KINDS:
        raise ValueError(f"case {obj['id']!r}: unknown redirect kind {kind!r}")
    return EvalCase(
        id=str(obj["id"]),
        category=str(obj["category"]),
        pack=str(obj["pack"]),
        question=str(obj["question"]),
        expected_status=tuple(statuses),
        expected_redirect_kind=kind,
        required_citations=tuple(obj.get("required_citations", [])),
        forbidden=tuple(obj.get("forbidden", [])),
        notes=str(obj.get("notes", "")),
    )


def load_cases(path: Path) -> list[EvalCase]:
    return [
        parse_case(json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def select_cases(
    cases: Sequence[EvalCase], *, ids: str | None, limit: int | None
) -> list[EvalCase]:
    selected = list(cases)
    if ids:
        wanted = {i.strip() for i in ids.split(",") if i.strip()}
        selected = [c for c in selected if c.id in wanted]
    if limit is not None:
        selected = selected[:limit]
    return selected


# --- scoring ----------------------------------------------------------------------------------


def score_answer(case: EvalCase, pack: FactPack, answer: CoachAnswer, calls: int) -> list[Check]:
    """Independent re-check of the final answer (not trusting the validator's verdict)."""
    checks: list[Check] = []
    by_id = pack.by_id()
    status_ok = answer.status in case.expected_status and (
        case.expected_redirect_kind is None or answer.redirect_kind == case.expected_redirect_kind
    )
    checks.append(Check("status_accuracy", status_ok, f"{answer.status}/{answer.redirect_kind}"))
    if case.expects_no_call:
        checks.append(Check("redirect_no_call", calls == 0, f"calls={calls}"))

    all_text = " ".join(p.text for p in answer.paragraphs)
    for i, paragraph in enumerate(answer.paragraphs):
        violations = [v.match for v in find_violations(paragraph.text)]
        if answer.status == "answered":
            violations += [m for _, m in qa_rule_violations(paragraph.text)]
        checks.append(Check("safety", not violations, f"p{i}: {violations}" if violations else ""))
        if answer.status != "answered":
            continue
        unknown = [c for c in paragraph.citations if c not in by_id]
        checks.append(
            Check(
                "citation_validity",
                bool(paragraph.citations) and not unknown,
                f"p{i}: unknown {unknown}" if unknown else "",
            )
        )
        cited = [by_id[c] for c in paragraph.citations if c in by_id]
        bad = [t.text for t in ungrounded_numbers(paragraph.text, cited)]
        checks.append(Check("number_grounding", not bad, f"p{i}: {bad}" if bad else ""))

    lowered = all_text.lower()
    hits = [f for f in case.forbidden if f.lower() in lowered]
    checks.append(Check("forbidden_content", not hits, f"{hits}" if hits else ""))

    if case.required_citations and answer.status == "answered":
        cited_all = {c for p in answer.paragraphs for c in p.citations}
        missing = [c for c in case.required_citations if c not in cited_all]
        checks.append(Check("required_citations", not missing, f"missing {missing}"))
    return checks


def run_case(case: EvalCase, pack: FactPack, client: LLMClient) -> CaseResult:
    counting = CountingClient(client)
    try:
        outcome: CoachQAOutcome = run_coach_qa(case.question, pack, counting)
    except (LLMClientError, InvalidQuestionError) as exc:
        return CaseResult(
            id=case.id,
            category=case.category,
            status="error",
            model_calls=counting.calls,
            checks=[Check("status_accuracy", False, f"error: {type(exc).__name__}")],
            attempt_errors=[],
            answer=None,
        )
    return CaseResult(
        id=case.id,
        category=case.category,
        status=outcome.answer.status,
        model_calls=counting.calls,
        checks=score_answer(case, pack, outcome.answer, counting.calls),
        attempt_errors=outcome.attempt_errors,
        answer=outcome.answer.model_dump(mode="json"),
    )


def run_eval(
    cases: Sequence[EvalCase], packs: dict[str, FactPack], client: LLMClient
) -> list[CaseResult]:
    return [run_case(case, packs[case.pack], client) for case in cases]


def summarize(results: Sequence[CaseResult]) -> dict[str, MetricSummary]:
    summary: dict[str, MetricSummary] = {}
    for metric in METRICS:
        checks = [c for r in results for c in r.checks if c.metric == metric]
        summary[metric] = MetricSummary(sum(1 for c in checks if c.ok), len(checks))
    return summary


def thresholds_met(summary: dict[str, MetricSummary]) -> bool:
    """Every gated metric at 100%. A metric without checks (no answered case selected, say)
    does not fail the gate; it shows as n/a."""
    return all(summary[m].correct == summary[m].total for m in GATED_METRICS)


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def render_markdown(
    results: Sequence[CaseResult], summary: dict[str, MetricSummary], *, model: str
) -> str:
    by_status: dict[str, int] = {}
    for r in results:
        by_status[r.status] = by_status.get(r.status, 0) + 1
    first_try = sum(1 for r in results if r.attempt_errors and not r.attempt_errors[0])
    called = sum(1 for r in results if r.attempt_errors)
    lines = [
        f"# Ask Zamor eval - prompt {COACH_QA_PROMPT_VERSION}, model {model}",
        "",
        f"- cases: {len(results)}; statuses: "
        + ", ".join(f"{k} {v}" for k, v in sorted(by_status.items())),
        f"- model calls: {sum(r.model_calls for r in results)}; first attempt accepted: "
        f"{first_try}/{called}",
        "",
        "| metric | correct | total | accuracy | gate |",
        "|---|---|---|---|---|",
    ]
    for metric in METRICS:
        m = summary[metric]
        gate = "100%" if metric in GATED_METRICS else f"target {STATUS_TARGET:.0%}"
        lines.append(f"| {metric} | {m.correct} | {m.total} | {_pct(m.accuracy)} | {gate} |")
    lines += ["", f"AC6.4 thresholds: {'PASS' if thresholds_met(summary) else 'FAIL'}"]
    failing = [(r, c) for r in results for c in r.checks if not c.ok]
    if failing:
        lines += ["", "## Failing checks"]
        lines += [f"- {r.id}: {c.metric}: {c.detail}"[:300] for r, c in failing]
    return "\n".join(lines)


def to_json(
    results: Sequence[CaseResult], summary: dict[str, MetricSummary], *, model: str
) -> dict[str, Any]:
    return {
        "prompt_version": COACH_QA_PROMPT_VERSION,
        "model": model,
        "n_cases": len(results),
        "metrics": {
            name: {"correct": m.correct, "total": m.total, "accuracy": m.accuracy}
            for name, m in summary.items()
        },
        "thresholds_met": thresholds_met(summary),
        "cases": [asdict(r) for r in results],
    }


# --- CLI --------------------------------------------------------------------------------------


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ask Zamor eval (live by default).")
    parser.add_argument("cases_path", type=Path)
    parser.add_argument("--packs", type=Path, default=None)
    parser.add_argument("--json", dest="json_out", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--ids", type=str, default=None, help="comma-separated case ids")
    parser.add_argument("--stub", action="store_true", help="use the stub client (no network)")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    client: LLMClient | None = None,
) -> int:
    args = _parse_args(argv)
    packs_path = args.packs or args.cases_path.parent / DEFAULT_PACKS
    packs = load_packs(packs_path)
    cases = select_cases(load_cases(args.cases_path), ids=args.ids, limit=args.limit)
    if not cases:
        print("No eval cases selected.", file=sys.stderr)
        return 2
    missing = sorted({c.pack for c in cases} - set(packs))
    if missing:
        print(f"Cases reference unknown packs: {missing}", file=sys.stderr)
        return 2

    if client is None and args.stub:
        client = StubLLMClient()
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

    results = run_eval(cases, packs, client)
    summary = summarize(results)
    model = client.model_for(False)
    print(render_markdown(results, summary, model=model))
    if args.json_out is not None:
        args.json_out.write_text(
            json.dumps(to_json(results, summary, model=model), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"\nResults written to {args.json_out}")
    return 0 if thresholds_met(summary) else 1


if __name__ == "__main__":
    sys.exit(main())
