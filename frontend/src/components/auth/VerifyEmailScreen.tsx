"use client";

import { verifyEmail } from "@/lib/api/endpoints";
import {
  CONTINUE_LABEL,
  LINK_INVALID_TEXT,
  LINK_INVALID_TITLE,
  VERIFY_ASK_NEW,
  VERIFY_CHECKING,
  VERIFY_DONE_TEXT,
  VERIFY_DONE_TITLE,
  VERIFY_TITLE,
} from "@/lib/auth/copy";
import { NETWORK_ERROR_MESSAGE } from "@/lib/api/client";
import { LinkResult } from "./LinkResult";
import { useEmailLinkAction } from "./useEmailLink";

/**
 * `/verify-email#token=...` (docs/API.md "Email links"): confirms the account's email on open.
 * Works signed in or out. Any unusable link (unknown, expired, used, missing) gets one answer
 * and the way to ask for a new link (Settings on /you, which signs in first when needed).
 */
export function VerifyEmailScreen() {
  const state = useEmailLinkAction((token) => verifyEmail({ token }));

  if (state.kind === "working") return <LinkResult title={VERIFY_TITLE} busy={VERIFY_CHECKING} />;
  if (state.kind === "done") {
    return (
      <LinkResult title={VERIFY_DONE_TITLE} action={{ href: "/today", label: CONTINUE_LABEL }} testId="verify-done">
        <p>{VERIFY_DONE_TEXT}</p>
      </LinkResult>
    );
  }
  if (state.code === "network_error") {
    return (
      <LinkResult title={VERIFY_TITLE} tone="error" testId="verify-failed">
        <p>{NETWORK_ERROR_MESSAGE}</p>
      </LinkResult>
    );
  }
  return (
    <LinkResult title={LINK_INVALID_TITLE} tone="error" action={{ href: "/you#account", label: VERIFY_ASK_NEW }} testId="verify-failed">
      <p>{LINK_INVALID_TEXT}</p>
    </LinkResult>
  );
}
