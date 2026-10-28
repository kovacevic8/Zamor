import type { ReactNode } from "react";
import { PublicShell } from "@/components/site/PublicShell";
import { SITE_FONT_CLASS } from "@/lib/siteFonts";
import "../site.css";

/** Public shell for /privacy and /terms: the website's look, the wordmark (home link) on top, no app navigation. */
export default function LegalLayout({ children }: { children: ReactNode }) {
  return (
    <PublicShell variant="legal" fontClassName={SITE_FONT_CLASS}>
      {children}
    </PublicShell>
  );
}
