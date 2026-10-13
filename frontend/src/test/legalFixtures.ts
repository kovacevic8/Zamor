import type { LegalDocument } from "@/lib/api/types";

/**
 * `GET /legal/{privacy|terms}` bodies (backend/app/schemas/legal.py `LegalDocumentOut`). The
 * template one mirrors the unfilled file the backend serves before the owner fills it in.
 */
export const LEGAL_PRIVACY_TEMPLATE_FIXTURE: LegalDocument = {
  version: "a1b2c3d4e5f6",
  is_template: true,
  content_markdown: [
    "# Privacy notice",
    "",
    "<!-- TEMPLATE: replace before launch -->",
    "",
    "Zamor keeps your training data **private by default**. This page explains what we store.",
    "",
    "## What we store",
    "",
    "- Your account details (email, name, date of birth)",
    "- The sessions you log, in your own words",
    "- Estimates computed from them, each with its *confidence* and source",
    "",
    "## Contact",
    "",
    "Write to [privacy@example.com](mailto:privacy@example.com) or read the [terms](/terms).",
  ].join("\n"),
};

export const LEGAL_TERMS_FIXTURE: LegalDocument = {
  version: "0f1e2d3c4b5a",
  is_template: false,
  content_markdown: [
    "Terms for using Zamor.",
    "",
    "1. Load numbers are estimates.",
    "2. You can delete your account at any time.",
    "",
    "<script>alert(1)</script> and a [bad link](javascript:alert(1)).",
  ].join("\n"),
};
