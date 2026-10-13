"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { BACK_LINK_CLASS } from "@/components/account/DataScreen";
import { SHARING_LINK_CLASS } from "@/components/sharing/SharingScreen";
import { Button, Card, ErrorMessage, PageTitle } from "@/components/ui";
import { UPLOAD_ABORTED_CODE, isApiError } from "@/lib/api/client";
import { deleteRecovery, getImportJob, importAppleHealth } from "@/lib/api/endpoints";
import type { ImportCounts, ImportJobOut } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import {
  ACCEPTED_EXTENSIONS,
  ACCEPT_ATTRIBUTE,
  APPLE_HEADING,
  BACK_TO_YOU,
  CANCEL_UPLOAD,
  CONNECT_INTRO,
  CONNECT_TITLE,
  FILE_HINT,
  FILE_LABEL,
  HEALTH_CONNECT_HEADING,
  HEALTH_CONNECT_NOTE,
  HOW_TO_HEADING,
  HOW_TO_STEPS,
  IMPORT_BUTTON,
  IMPORT_ERROR,
  INVALID_FILE,
  JOB_CHECK_ERROR,
  NO_FILE_CHOSEN,
  PRIVACY_LINES,
  READING_LEAVE_NOTE,
  READING_STATUS,
  REMOVE_BUTTON,
  REMOVE_CANCEL,
  REMOVE_CONFIRM,
  REMOVE_CONFIRM_HEADING,
  REMOVE_CONFIRM_TEXT,
  REMOVE_DONE,
  REMOVE_ERROR,
  REMOVE_HEADING,
  REMOVE_TEXT,
  RESULT_HEADING,
  REVIEW_WORKOUTS_LINK,
  STILL_WORKING,
  TOO_LARGE,
  UPLOAD_CANCELLED,
  WRONG_FILE,
  importRateLimited,
  importResultLines,
  reviewWorkoutsLink,
  uploadingStatus,
} from "@/lib/integrations/copy";
import { pollImportJob } from "@/lib/integrations/importJob";
import { RECOVERY_LINK, RECOVERY_TITLE } from "@/lib/recovery/copy";
import { useMutation } from "@/lib/phase3/hooks";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { ConnectedApps } from "./ConnectedApps";

type ImportState =
  | { kind: "idle" }
  | { kind: "uploading"; percent: number | null }
  /** The upload is on the server (202) and the background job is being polled. */
  | { kind: "reading" }
  | { kind: "done"; counts: ImportCounts }
  /** Polling gave up after about 15 minutes; the job may still finish. */
  | { kind: "still-working" }
  | { kind: "cancelled" }
  | { kind: "error"; message: string };

/** Whether the file name ends in one of the accepted extensions (the server checks the content too). */
export function hasAcceptedExtension(name: string): boolean {
  const lower = name.toLowerCase();
  return ACCEPTED_EXTENSIONS.some((extension) => lower.endsWith(extension));
}

/** Athlete-facing text for an import failure (docs/API.md "Errors": 413, 415, 422, 429). */
export function importErrorMessage(error: unknown): string {
  if (!isApiError(error)) return IMPORT_ERROR;
  if (error.status === 429 || error.code === "rate_limited") return importRateLimited(error.retryAfter);
  if (error.code === "import_too_large" || error.status === 413) {
    // The API's message names the configured limit ("the limit is 512 MB"); it is user-facing.
    return error.code === "import_too_large" ? error.message : TOO_LARGE;
  }
  if (error.code === "unsupported_import_file" || error.status === 415) return WRONG_FILE;
  if (error.code === "invalid_import" || error.code === "validation_error") return INVALID_FILE;
  if (error.code === "network_error") return error.message;
  return IMPORT_ERROR;
}

/** Athlete-facing text for a `failed` job: the API's safety-reviewed message, else by code. */
export function importJobErrorMessage(job: Pick<ImportJobOut, "error_code" | "error_message">): string {
  if (job.error_message) return job.error_message;
  if (job.error_code === "invalid_import") return INVALID_FILE;
  if (job.error_code === "import_too_large") return TOO_LARGE;
  return IMPORT_ERROR;
}

/**
 * "Connect data" (`/you/connections`, Phase 6, AC6.1; integrations AC I-5): the connected apps
 * (WHOOP, Garmin; `ConnectedApps`) above the Apple Health file import (how-to,
 * privacy lines, file picker, upload with progress, result counts, errors), the honest Health
 * Connect note, and deleting the imported heart rate and sleep values.
 */
export function ConnectDataScreen() {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const inputId = useId();
  const hintId = useId();
  const errorId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [state, setState] = useState<ImportState>({ kind: "idle" });
  const [confirmingRemove, setConfirmingRemove] = useState(false);
  const [removed, setRemoved] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const remove = useMutation(deleteRecovery, REMOVE_ERROR);
  const busy = state.kind === "uploading" || state.kind === "reading";

  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      controller.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (state.kind === "done") resultHeading.current?.focus();
  }, [state.kind]);

  function handleFileChange(next: File | null) {
    setFile(next);
    setState({ kind: "idle" });
    setFileError(next && !hasAcceptedExtension(next.name) ? WRONG_FILE : null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (!file) {
      setFileError(NO_FILE_CHOSEN);
      return;
    }
    if (!hasAcceptedExtension(file.name)) {
      setFileError(WRONG_FILE);
      return;
    }
    setFileError(null);
    const abort = new AbortController();
    controller.current = abort;
    setState({ kind: "uploading", percent: 0 });
    let jobId: string;
    try {
      const accepted = await importAppleHealth(file, {
        signal: abort.signal,
        onProgress: ({ loaded, total }) => {
          if (total !== null && total > 0 && loaded >= total) {
            setState({ kind: "reading" });
            return;
          }
          setState({ kind: "uploading", percent: total ? Math.min(99, Math.floor((loaded / total) * 100)) : null });
        },
      });
      jobId = accepted.job_id;
    } catch (error) {
      controller.current = null;
      if (isApiError(error) && error.code === UPLOAD_ABORTED_CODE) {
        // An unmount aborts too; there is nothing left to update then.
        if (mounted.current) setState({ kind: "cancelled" });
        return;
      }
      if (redirectIfUnauthorized(error)) return;
      setState({ kind: "error", message: importErrorMessage(error) });
      return;
    }

    // The parse runs in the background: poll until done or failed (stops on unmount).
    setState({ kind: "reading" });
    try {
      const outcome = await pollImportJob(jobId, { fetchJob: getImportJob, signal: abort.signal });
      if (outcome.kind === "aborted") return;
      if (outcome.kind === "timeout") {
        setState({ kind: "still-working" });
        return;
      }
      const { job } = outcome;
      if (job.status === "done" && job.counts) setState({ kind: "done", counts: job.counts });
      else setState({ kind: "error", message: importJobErrorMessage(job) });
    } catch (error) {
      if (abort.signal.aborted) return;
      if (redirectIfUnauthorized(error)) return;
      setState({ kind: "error", message: JOB_CHECK_ERROR });
    } finally {
      if (controller.current === abort) controller.current = null;
    }
  }

  async function handleRemove() {
    if ((await remove.run("apple_health")) === null) return;
    setConfirmingRemove(false);
    setRemoved(true);
  }

  const status =
    state.kind === "uploading"
      ? uploadingStatus(state.percent)
      : state.kind === "reading"
        ? READING_STATUS
        : state.kind === "still-working"
          ? STILL_WORKING
          : state.kind === "cancelled"
            ? UPLOAD_CANCELLED
            : "";
  const describedBy = [hintId, fileError ? errorId : null].filter(Boolean).join(" ");

  return (
    <div className="flex flex-col gap-6">
      <Link href="/you" className={BACK_LINK_CLASS}>
        <span aria-hidden="true">‹&nbsp;</span>
        {BACK_TO_YOU}
      </Link>
      <PageTitle>{CONNECT_TITLE}</PageTitle>
      <p className="text-sm text-muted">{CONNECT_INTRO}</p>

      <ConnectedApps />

      <section aria-labelledby="apple-heading" className="flex flex-col gap-3">
        <h2 id="apple-heading" className="text-lg font-bold">
          {APPLE_HEADING}
        </h2>
        <Card className="flex flex-col gap-2">
          <h3 className="text-base font-semibold">{HOW_TO_HEADING}</h3>
          <ol className="list-decimal pl-5 text-sm" data-testid="how-to-steps">
            {HOW_TO_STEPS.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </Card>
        <ul className="flex flex-col gap-1 rounded-card bg-primary-soft p-4 text-sm" data-testid="import-privacy">
          {PRIVACY_LINES.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>

        <form onSubmit={(event) => void handleSubmit(event)} noValidate className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor={inputId} className="text-sm font-medium">
              {FILE_LABEL}
            </label>
            <p id={hintId} className="text-sm text-muted">
              {FILE_HINT}
            </p>
            <input
              id={inputId}
              type="file"
              accept={ACCEPT_ATTRIBUTE}
              disabled={busy}
              aria-describedby={describedBy}
              aria-invalid={fileError ? true : undefined}
              onChange={(event) => handleFileChange(event.target.files?.[0] ?? null)}
              className={cn(
                "min-h-11 w-full rounded-button border bg-surface px-3 py-2 text-base",
                "file:mr-3 file:min-h-9 file:rounded-chip file:border-0 file:bg-primary-soft file:px-3 file:font-semibold file:text-foreground",
                fileError ? "border-error" : "border-border",
              )}
            />
            {fileError ? (
              <p id={errorId} className="text-sm font-medium text-error" data-testid="file-error">
                {fileError}
              </p>
            ) : null}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" loading={busy} disabled={busy}>
              {IMPORT_BUTTON}
            </Button>
            {state.kind === "uploading" ? (
              <Button variant="secondary" onClick={() => controller.current?.abort()}>
                {CANCEL_UPLOAD}
              </Button>
            ) : null}
          </div>
          {state.kind === "uploading" ? (
            <progress
              className="h-2 w-full accent-primary"
              max={100}
              value={state.percent ?? undefined}
              aria-label={uploadingStatus(state.percent)}
            />
          ) : null}
          <p role="status" aria-live="polite" data-testid="import-status" className={cn("text-sm", status ? "" : "sr-only")}>
            {status}
          </p>
          {state.kind === "reading" || state.kind === "still-working" ? (
            <p className="text-sm text-muted" data-testid="import-leave-note">
              {READING_LEAVE_NOTE}
            </p>
          ) : null}
          {state.kind === "error" ? <ErrorMessage>{state.message}</ErrorMessage> : null}
        </form>

        {state.kind === "done" ? (
          <Card as="section" aria-labelledby="import-result-heading" className="flex flex-col gap-2" data-testid="import-result">
            <h3 id="import-result-heading" ref={resultHeading} tabIndex={-1} className="text-base font-semibold">
              {RESULT_HEADING}
            </h3>
            <ul className="list-disc pl-5 text-sm">
              {importResultLines(state.counts).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            {state.counts.workouts_new > 0 ? (
              <Link href="/you/connections/workouts" className={SHARING_LINK_CLASS}>
                <span>{reviewWorkoutsLink(state.counts.workouts_new)}</span>
                <span aria-hidden="true">›</span>
              </Link>
            ) : null}
          </Card>
        ) : null}

        <nav aria-label={APPLE_HEADING} className="flex flex-col gap-2">
          <Link href="/you/connections/workouts" className={SHARING_LINK_CLASS}>
            <span>{REVIEW_WORKOUTS_LINK}</span>
            <span aria-hidden="true">›</span>
          </Link>
          <Link href="/recovery" className={SHARING_LINK_CLASS}>
            <span className="flex flex-col">
              <span>{RECOVERY_TITLE}</span>
              <span className="text-sm font-normal text-muted">{RECOVERY_LINK}</span>
            </span>
            <span aria-hidden="true">›</span>
          </Link>
        </nav>
      </section>

      <section aria-labelledby="health-connect-heading" className="flex flex-col gap-2">
        <h2 id="health-connect-heading" className="text-lg font-bold">
          {HEALTH_CONNECT_HEADING}
        </h2>
        <p className="rounded-card border border-dashed border-border p-4 text-sm" data-testid="health-connect-note">
          {HEALTH_CONNECT_NOTE}
        </p>
      </section>

      <section aria-labelledby="remove-heading" className="flex flex-col gap-2">
        <h2 id="remove-heading" className="text-lg font-bold">
          {REMOVE_HEADING}
        </h2>
        <p className="text-sm">{REMOVE_TEXT}</p>
        {confirmingRemove ? (
          <Card className="flex flex-col gap-3" role="group" aria-labelledby="remove-confirm-heading">
            <h3 id="remove-confirm-heading" className="text-base font-semibold">
              {REMOVE_CONFIRM_HEADING}
            </h3>
            <p className="text-sm">{REMOVE_CONFIRM_TEXT}</p>
            <div className="flex flex-wrap gap-2">
              <Button loading={remove.busy} onClick={() => void handleRemove()}>
                {REMOVE_CONFIRM}
              </Button>
              <Button variant="secondary" disabled={remove.busy} onClick={() => setConfirmingRemove(false)}>
                {REMOVE_CANCEL}
              </Button>
            </div>
          </Card>
        ) : (
          <Button
            variant="secondary"
            fullWidth
            onClick={() => {
              setRemoved(false);
              remove.clearError();
              setConfirmingRemove(true);
            }}
          >
            {REMOVE_BUTTON}
          </Button>
        )}
        {remove.error ? <ErrorMessage>{remove.error}</ErrorMessage> : null}
        <p role="status" aria-live="polite" className={cn("text-sm", removed ? "" : "sr-only")} data-testid="remove-status">
          {removed ? REMOVE_DONE : ""}
        </p>
      </section>
    </div>
  );
}
