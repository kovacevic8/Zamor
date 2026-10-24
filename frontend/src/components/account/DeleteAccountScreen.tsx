"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { todayIso } from "@/components/auth/validation";
import { useAthleteCapabilities, useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, Input, PageTitle } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { deleteAccount } from "@/lib/api/endpoints";
import {
  ACCOUNT_DELETED_PATH,
  BACK_TO_DATA,
  CONFIRM_HINT,
  CONFIRM_LABEL,
  CONFIRM_WORD,
  CONTINUE_LABEL,
  DELETE_CHECK_DETAILS,
  DELETE_ERROR,
  DELETE_BACKUPS_LINE,
  DELETE_INTRO,
  DELETE_TITLE,
  DELETE_WHAT_STAYS,
  DELETING_STATUS,
  EXPORT_FIRST_LINK,
  EXPORT_FIRST_TEXT,
  FINAL_BACK_LABEL,
  FINAL_CONFIRM_LABEL,
  FINAL_HEADING,
  FINAL_TEXT,
  MINOR_LINE,
  PASSWORD_HINT,
  PASSWORD_INCORRECT,
  PASSWORD_LABEL,
  PASSWORD_REQUIRED,
  deleteRateLimited,
  deleteWhatGoes,
} from "@/lib/account/copy";
import { isMinorOn } from "@/lib/sharing/age";
import { useHydrated } from "@/lib/useHydrated";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { BACK_LINK_CLASS } from "./DataScreen";

type Step = "form" | "final";
type FocusTarget = "password" | "continue" | "final" | null;

/** True for the wrong-password 401: the session is still valid, so it is never "logged out". */
function isWrongPassword(error: unknown): boolean {
  return isApiError(error) && error.code === "invalid_credentials";
}

/**
 * Delete account (`/you/data/delete`, Phase 6): what is deleted, an offer to export first, the
 * password (re-authentication) and the typed word `DELETE` (Continue stays disabled until it is
 * exact), then a final "Delete your account now?" step. On 204 the cookie is gone and the
 * athlete lands on `/` with a neutral notice. A wrong password stays on this screen with an
 * inline error; only a 401 for any other reason (an expired session) goes to /login.
 * Minors get the same flow with one extra line suggesting they talk to a parent or guardian.
 */
export function DeleteAccountScreen() {
  const router = useRouter();
  const athlete = useOptionalAthlete();
  const hydrated = useHydrated();
  const isMinor = athlete ? isMinorOn(athlete, hydrated ? todayIso() : null) : false;
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const capabilities = useAthleteCapabilities();

  const [step, setStep] = useState<Step>("form");
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [focusTarget, setFocusTarget] = useState<FocusTarget>(null);

  const passwordRef = useRef<HTMLInputElement>(null);
  const continueRef = useRef<HTMLButtonElement>(null);
  const finalHeadingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (focusTarget === null) return;
    const target = { password: passwordRef, continue: continueRef, final: finalHeadingRef }[focusTarget].current;
    target?.focus();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- one-shot focus request after the step renders
    setFocusTarget(null);
  }, [focusTarget, step]);

  const confirmed = confirmText === CONFIRM_WORD;

  function handleContinue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!confirmed) return;
    setFormError(null);
    if (password.length === 0) {
      setPasswordError(PASSWORD_REQUIRED);
      setFocusTarget("password");
      return;
    }
    setPasswordError(null);
    setStep("final");
    setFocusTarget("final");
  }

  function handleBack() {
    setStep("form");
    setFocusTarget("continue");
  }

  async function handleDelete() {
    if (deleting) return;
    setDeleting(true);
    setFormError(null);
    try {
      await deleteAccount({ password, confirm: CONFIRM_WORD });
    } catch (error) {
      setDeleting(false);
      if (isWrongPassword(error)) {
        setStep("form");
        setPassword("");
        setPasswordError(PASSWORD_INCORRECT);
        setFocusTarget("password");
        return;
      }
      if (redirectIfUnauthorized(error)) return;
      setStep("form");
      if (isApiError(error) && (error.code === "rate_limited" || error.status === 429)) {
        setFormError(deleteRateLimited(error.retryAfter));
      } else if (isApiError(error) && error.code === "validation_error") {
        setFormError(DELETE_CHECK_DETAILS);
      } else if (isApiError(error) && error.code === "network_error") {
        setFormError(error.message);
      } else {
        setFormError(DELETE_ERROR);
      }
      setFocusTarget("continue");
      return;
    }
    setPassword("");
    router.replace(ACCOUNT_DELETED_PATH);
    router.refresh();
  }

  return (
    <div className="flex flex-col gap-6">
      <Link href="/you/data" className={BACK_LINK_CLASS}>
        <span aria-hidden="true">‹&nbsp;</span>
        {BACK_TO_DATA}
      </Link>
      <PageTitle>{DELETE_TITLE}</PageTitle>

      <section aria-labelledby="what-goes-heading" className="flex flex-col gap-2">
        <h2 id="what-goes-heading" className="text-base font-semibold">
          {DELETE_INTRO}
        </h2>
        <ul className="flex list-disc flex-col gap-1 pl-5 text-sm" data-testid="delete-what-goes">
          {deleteWhatGoes(capabilities).map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <p className="text-sm" data-testid="delete-backups-line">
          {DELETE_BACKUPS_LINE}
        </p>
        <p className="text-sm text-muted">{DELETE_WHAT_STAYS}</p>
      </section>

      {isMinor ? (
        <p className="rounded-card bg-surface p-4 text-sm font-semibold shadow-card" data-testid="delete-minor-line">
          {MINOR_LINE}
        </p>
      ) : null}

      <div className="flex flex-col gap-2 rounded-card bg-surface p-4 shadow-card">
        <p className="text-sm">{EXPORT_FIRST_TEXT}</p>
        <Link
          href="/you/data#export"
          className="inline-flex min-h-11 items-center justify-center rounded-button border border-border bg-surface px-4 py-2 text-base font-semibold hover:bg-surface-muted"
        >
          {EXPORT_FIRST_LINK}
        </Link>
      </div>

      {formError ? <ErrorMessage>{formError}</ErrorMessage> : null}

      {step === "form" ? (
        <form noValidate onSubmit={handleContinue} className="flex flex-col gap-4" aria-label={DELETE_TITLE}>
          <Input
            ref={passwordRef}
            id="delete-password"
            type="password"
            autoComplete="current-password"
            label={PASSWORD_LABEL}
            hint={PASSWORD_HINT}
            value={password}
            error={passwordError ?? undefined}
            onChange={(event) => {
              setPassword(event.target.value);
              if (passwordError) setPasswordError(null);
            }}
          />
          <Input
            id="delete-confirm"
            type="text"
            autoComplete="off"
            autoCapitalize="characters"
            autoCorrect="off"
            spellCheck={false}
            label={CONFIRM_LABEL}
            hint={CONFIRM_HINT}
            value={confirmText}
            onChange={(event) => setConfirmText(event.target.value)}
          />
          <Button ref={continueRef} type="submit" fullWidth disabled={!confirmed}>
            {CONTINUE_LABEL}
          </Button>
        </form>
      ) : (
        <section
          aria-labelledby="final-heading"
          className="flex flex-col gap-3 rounded-card border border-error bg-surface p-4"
          data-testid="delete-final"
        >
          <h2 id="final-heading" ref={finalHeadingRef} tabIndex={-1} className="text-lg font-bold">
            {FINAL_HEADING}
          </h2>
          <p className="text-sm">{FINAL_TEXT}</p>
          <Button fullWidth loading={deleting} onClick={() => void handleDelete()}>
            {FINAL_CONFIRM_LABEL}
          </Button>
          <Button variant="secondary" fullWidth disabled={deleting} onClick={handleBack}>
            {FINAL_BACK_LABEL}
          </Button>
          <p role="status" aria-live="polite" className={deleting ? "text-sm" : "sr-only"}>
            {deleting ? DELETING_STATUS : ""}
          </p>
        </section>
      )}
    </div>
  );
}
