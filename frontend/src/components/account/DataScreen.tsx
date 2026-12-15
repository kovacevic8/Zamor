"use client";

import Link from "next/link";
import { useState } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { exportAccount } from "@/lib/api/endpoints";
import type { ExportFormat } from "@/lib/api/types";
import {
  BACK_TO_YOU,
  DATA_TITLE,
  DELETE_SECTION_HEADING,
  DELETE_SECTION_LINK,
  DELETE_SECTION_TEXT,
  EXPORT_ERROR,
  EXPORT_HEADING,
  EXPORT_OPTIONS,
  EXPORT_OPTIONS_LABEL,
  EXPORT_INCLUDES_LABEL,
  EXPORT_PRIVACY_LINE,
  exportDone,
  exportIncludes,
  exportPreparing,
  exportRateLimited,
} from "@/lib/account/copy";
import { fallbackExportFilename, saveBlob } from "@/lib/account/download";
import { cn } from "@/lib/cn";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

export const BACK_LINK_CLASS =
  "inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline";

type ExportState =
  | { kind: "idle" }
  | { kind: "busy"; format: ExportFormat }
  | { kind: "done"; filename: string }
  | { kind: "error"; message: string };

function exportErrorMessage(error: unknown): string {
  if (isApiError(error)) {
    if (error.code === "rate_limited" || error.status === 429) return exportRateLimited(error.retryAfter);
    if (error.code === "network_error") return error.message;
  }
  return EXPORT_ERROR;
}

/**
 * "Your data" (`/you/data`, Phase 6): download a copy of the account (JSON, CSV zip, PDF) through
 * a same-origin fetch saved as a blob, and the way into deleting the account (its own screen).
 */
export function DataScreen() {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const capabilities = useAthleteCapabilities();
  const [state, setState] = useState<ExportState>({ kind: "idle" });
  const busy = state.kind === "busy";

  async function handleExport(format: ExportFormat) {
    if (busy) return;
    setState({ kind: "busy", format });
    try {
      const file = await exportAccount(format);
      const filename = file.filename ?? fallbackExportFilename(format);
      saveBlob(file.blob, filename);
      setState({ kind: "done", filename });
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setState({ kind: "error", message: exportErrorMessage(error) });
    }
  }

  const status = state.kind === "busy" ? exportPreparing(state.format) : state.kind === "done" ? exportDone(state.filename) : "";

  return (
    <div className="flex flex-col gap-6">
      <Link href="/you" className={BACK_LINK_CLASS}>
        <span aria-hidden="true">‹&nbsp;</span>
        {BACK_TO_YOU}
      </Link>
      <PageTitle>{DATA_TITLE}</PageTitle>

      <section id="export" aria-labelledby="export-heading" className="flex flex-col gap-3">
        <h2 id="export-heading" className="text-lg font-bold">
          {EXPORT_HEADING}
        </h2>
        <p className="text-sm">{EXPORT_PRIVACY_LINE}</p>
        <ul aria-label={EXPORT_OPTIONS_LABEL} className="flex flex-col gap-2">
          {EXPORT_OPTIONS.map((option) => {
            const loading = state.kind === "busy" && state.format === option.format;
            return (
              <li key={option.format}>
                <button
                  type="button"
                  data-testid={`export-${option.format}`}
                  disabled={busy}
                  aria-busy={loading || undefined}
                  onClick={() => void handleExport(option.format)}
                  className={cn(
                    "flex min-h-14 w-full items-center justify-between gap-3 rounded-card border border-border bg-surface px-4 py-3 text-left shadow-card",
                    "hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-60",
                  )}
                >
                  <span className="flex flex-col">
                    <span className="text-base font-semibold">Download {option.title}</span>
                    <span className="text-sm text-muted">{option.description}</span>
                  </span>
                  <span aria-hidden="true">{loading ? <Spinner size="sm" /> : "↓"}</span>
                </button>
              </li>
            );
          })}
        </ul>
        <details data-testid="export-includes-disclosure">
          <summary className="inline-flex min-h-11 cursor-pointer items-center text-sm text-muted underline-offset-2 hover:text-foreground hover:underline">
            {EXPORT_INCLUDES_LABEL}
          </summary>
          <ul aria-label={EXPORT_INCLUDES_LABEL} className="flex list-disc flex-col gap-1 pl-5 text-sm" data-testid="export-includes">
            {exportIncludes(capabilities).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </details>
        <p role="status" aria-live="polite" data-testid="export-status" className={cn("text-sm", status ? "" : "sr-only")}>
          {status}
        </p>
        {state.kind === "error" ? <ErrorMessage>{state.message}</ErrorMessage> : null}
      </section>

      <section aria-labelledby="delete-heading" className="flex flex-col gap-3 rounded-card border border-error p-4">
        <h2 id="delete-heading" className="text-lg font-bold">
          {DELETE_SECTION_HEADING}
        </h2>
        <p className="text-sm">{DELETE_SECTION_TEXT}</p>
        <Link
          href="/you/data/delete"
          className="flex min-h-11 items-center justify-between rounded-button border border-error bg-surface px-4 py-2 text-base font-semibold hover:bg-error-soft"
        >
          <span>{DELETE_SECTION_LINK}</span>
          <span aria-hidden="true">›</span>
        </Link>
      </section>
    </div>
  );
}
