"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { SessionReview } from "@/components/session/SessionReview";
import { Button, ErrorMessage, Input, TextArea } from "@/components/ui";
import { ApiError, isApiError } from "@/lib/api/client";
import { parseSession } from "@/lib/api/endpoints";
import type { ParsedSession, ProposalTitle, SessionCreateRequest } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { isIsoDate } from "@/lib/load/week";
import {
  BACK_TO_PLAN_DETAILS,
  BUILD_PLAN_LABEL,
  DESCRIBE_ERROR,
  PLAN_DATE_ERROR,
  PLAN_DATE_LABEL,
  PLAN_DESCRIBE_HINT,
  PLAN_DESCRIBE_LABEL,
  PLAN_PARSE_ERROR,
  PLAN_REVIEW_INTRO,
  PLAN_REVIEW_TITLE,
  PLAN_SAVE_ERROR,
  PLAN_TITLE_LABEL,
  PLAN_TITLE_MAX,
  PROPOSAL_TITLE_ERROR,
  PROPOSAL_TITLE_LABEL,
  invalidPlanMessage,
  titleCounter,
  titleLength,
  validatePlanTitle,
} from "@/lib/planning/copy";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

/** The log box's limit (`ParseRequest.text`). */
const DESCRIBE_MAX = 4000;

export type PlanInput = { title: string; planned_date: string; plan: ParsedSession };

type PlanBuilderProps = {
  idPrefix: string;
  heading: string;
  titleHint: string;
  /**
   * A fixed list of titles (a coach's proposal, `ProposalTitle`): a radio group, no free text.
   * Omitted: a free title of up to 60 characters (the athlete's own plan).
   */
  titleOptions?: readonly ProposalTitle[];
  today: string;
  submitLabel: string;
  /** Extra fields under the date (the coach's athlete picker). */
  extra?: ReactNode;
  /** Checks the extra fields; false keeps the athlete on the first step. */
  validateExtra?: () => boolean;
  /** Saves the plan; throw an `ApiError` to show its message on the review. */
  onSubmit: (input: PlanInput) => Promise<void>;
  onCancel: () => void;
  /** Codes whose message is replaced (e.g. a 404 on propose). */
  describeError?: (error: ApiError) => string | null;
};

type Stage = { kind: "details" } | { kind: "review"; draft: ParsedSession; parseRunId: string; text: string };

/** The fixed proposal titles as one radio group (native radios: arrow keys move, Space selects). */
function TitleChoices({
  idPrefix,
  options,
  hint,
  value,
  onChange,
  error,
}: {
  idPrefix: string;
  options: readonly ProposalTitle[];
  hint: string;
  value: string;
  onChange: (next: ProposalTitle) => void;
  error?: string;
}) {
  const hintId = useId();
  const errorId = useId();
  return (
    <fieldset className="flex flex-col gap-2" aria-describedby={[hintId, error ? errorId : null].filter(Boolean).join(" ")} data-testid="title-choices">
      <legend className="text-sm font-medium">{PROPOSAL_TITLE_LABEL}</legend>
      <p id={hintId} className="text-sm text-muted">
        {hint}
      </p>
      <ul className="grid grid-cols-2 gap-2">
        {options.map((option, index) => {
          const checked = value === option;
          const id = index === 0 ? `${idPrefix}-title` : `${idPrefix}-title-${String(index)}`;
          return (
            <li key={option}>
              <label
                htmlFor={id}
                className={cn(
                  "flex h-full min-h-11 cursor-pointer items-center gap-2 rounded-card border px-3 py-2",
                  checked ? "border-primary bg-primary-soft font-semibold" : "border-border bg-surface",
                )}
              >
                <input
                  id={id}
                  type="radio"
                  name={`${idPrefix}-title`}
                  value={option}
                  checked={checked}
                  onChange={() => onChange(option)}
                  className="h-5 w-5 shrink-0 accent-[var(--primary)]"
                />
                <span className="text-sm">{option}</span>
              </label>
            </li>
          );
        })}
      </ul>
      {error ? (
        <p id={errorId} className="text-sm text-error">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

/**
 * Plans a session in two steps: title (up to 60 characters, with a counter; or, for a coach's
 * proposal, one of the fixed titles), planned date and a
 * description in the athlete's or coach's own words; then "Check the plan", the Decode review
 * in its plan variant (every field editable, no notes kept). The description only feeds the
 * parser: the stored plan is structure only (docs/API.md "Planning (Phase 5)").
 */
export function PlanBuilder({
  idPrefix,
  heading,
  titleHint,
  titleOptions,
  today,
  submitLabel,
  extra,
  validateExtra,
  onSubmit,
  onCancel,
  describeError,
}: PlanBuilderProps) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const capabilities = useAthleteCapabilities();
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(today);
  const [text, setText] = useState("");
  const [errors, setErrors] = useState<{ title?: string; date?: string; text?: string }>({});
  const [parsing, setParsing] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [stage, setStage] = useState<Stage>({ kind: "details" });
  const length = titleLength(title);

  async function handleBuild(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = {
      title: titleOptions ? (titleOptions.some((option) => option === title) ? undefined : PROPOSAL_TITLE_ERROR) : validatePlanTitle(title),
      date: isIsoDate(date) ? undefined : PLAN_DATE_ERROR,
      text: text.trim().length === 0 ? DESCRIBE_ERROR : undefined,
    };
    setErrors(found);
    const extraOk = validateExtra ? validateExtra() : true;
    const first = (["title", "date", "text"] as const).find((key) => found[key]);
    if (first) {
      document.getElementById(`${idPrefix}-${first}`)?.focus();
      return;
    }
    if (!extraOk) return;
    setParsing(true);
    setProblem(null);
    try {
      const response = await parseSession({ text: text.trim(), session_date: date });
      if (response.status !== "success" || !response.draft) {
        setProblem(PLAN_PARSE_ERROR);
        return;
      }
      setStage({ kind: "review", draft: response.draft, parseRunId: response.parse_run_id, text: text.trim() });
    } catch (error) {
      if (!redirectIfUnauthorized(error)) setProblem(isApiError(error) && error.code === "parser_unavailable" ? error.message : PLAN_PARSE_ERROR);
    } finally {
      setParsing(false);
    }
  }

  async function handleSave(request: SessionCreateRequest): Promise<{ id: string } | void> {
    try {
      await onSubmit({ title: title.trim(), planned_date: date, plan: request.session });
      return { id: "plan" };
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      if (isApiError(error)) {
        const message = error.code === "invalid_plan" ? invalidPlanMessage(capabilities.serve_counts) : (describeError?.(error) ?? error.message);
        throw new ApiError({ status: error.status, code: error.code, message });
      }
      throw new ApiError({ status: 0, code: "unknown", message: PLAN_SAVE_ERROR });
    }
  }

  if (stage.kind === "review") {
    return (
      <SessionReview
        key={stage.parseRunId}
        draft={stage.draft}
        text={stage.text}
        parseRunId={stage.parseRunId}
        onClarify={() => undefined}
        onBack={() => setStage({ kind: "details" })}
        onSave={handleSave}
        variant={{ kind: "plan", title: PLAN_REVIEW_TITLE, intro: `${title.trim()} · ${PLAN_REVIEW_INTRO}`, submitLabel, backLabel: BACK_TO_PLAN_DETAILS }}
      />
    );
  }

  return (
    <form
      onSubmit={(event) => void handleBuild(event)}
      noValidate
      aria-labelledby={`${idPrefix}-heading`}
      className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card"
      data-testid="plan-builder"
    >
      <h2 id={`${idPrefix}-heading`} className="text-lg font-bold">
        {heading}
      </h2>
      {titleOptions ? (
        <TitleChoices idPrefix={idPrefix} options={titleOptions} hint={titleHint} value={title} onChange={setTitle} error={errors.title} />
      ) : (
        <div className="flex flex-col gap-1">
          <Input
            id={`${idPrefix}-title`}
            label={PLAN_TITLE_LABEL}
            hint={titleHint}
            autoComplete="off"
            value={title}
            error={errors.title}
            onChange={(event) => setTitle(event.target.value)}
          />
          <p className={length > PLAN_TITLE_MAX ? "text-right text-xs font-semibold text-error" : "text-right text-xs text-muted"} aria-live="polite" data-testid="title-counter">
            {titleCounter(length)}
          </p>
        </div>
      )}
      <Input
        id={`${idPrefix}-date`}
        type="date"
        label={PLAN_DATE_LABEL}
        value={date}
        error={errors.date}
        onChange={(event) => setDate(event.target.value)}
      />
      {extra}
      <TextArea
        id={`${idPrefix}-text`}
        label={PLAN_DESCRIBE_LABEL}
        hint={PLAN_DESCRIBE_HINT}
        rows={4}
        maxLength={DESCRIBE_MAX}
        value={text}
        error={errors.text}
        onChange={(event) => setText(event.target.value)}
      />
      {problem ? <ErrorMessage>{problem}</ErrorMessage> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={parsing}>
          {BUILD_PLAN_LABEL}
        </Button>
        <Button variant="secondary" disabled={parsing} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
