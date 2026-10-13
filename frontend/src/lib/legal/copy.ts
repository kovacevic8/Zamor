import type { LegalKind } from "@/lib/api/types";

/** Copy for the public legal pages (`/privacy`, `/terms`). */
export const LEGAL_COPY = {
  titles: { privacy: "Privacy notice", terms: "Terms of use" } satisfies Record<LegalKind, string>,
  /** Shown while the backend still serves the unfilled template (`is_template: true`). */
  draftNotice: "This is a draft and will be replaced before launch.",
  loading: "Loading",
  loadFailed: "We couldn't load this page. Check your connection and try again.",
  retry: "Try again",
  version: "Version",
  home: "Home",
} as const;
