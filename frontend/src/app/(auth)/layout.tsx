import type { ReactNode } from "react";
import { PublicShell } from "@/components/site/PublicShell";
import { SITE_FONT_CLASS } from "@/lib/siteFonts";
import "../site.css";

/**
 * Shell for log in / sign up and the email link screens: the public website's look (cream,
 * Geist, the wordmark linking home, the hero photo beside the form from `lg`), no app navigation.
 */
export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <PublicShell variant="auth" fontClassName={SITE_FONT_CLASS}>
      {children}
    </PublicShell>
  );
}
