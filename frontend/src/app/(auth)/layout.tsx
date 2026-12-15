import { headers } from "next/headers";
import type { ReactNode } from "react";
import { PublicShell } from "@/components/site/PublicShell";
import { isNativeApp } from "@/lib/nativeApp";
import { SITE_FONT_CLASS } from "@/lib/siteFonts";
import "../site.css";
import "../app.css";

/**
 * Shell for log in / sign up and the email link screens: the public website's look (cream,
 * Geist, the wordmark linking home, the hero photo beside the form from `lg`), no app navigation.
 * Inside the iPhone app (`ios/`, recognised by its user agent) the same screens use the app's
 * dark look, so signing in does not flash a light page between the launch screen and Today.
 */
export default async function AuthLayout({ children }: { children: ReactNode }) {
  const native = isNativeApp((await headers()).get("user-agent"));
  return (
    <PublicShell variant="auth" fontClassName={SITE_FONT_CLASS} theme={native ? "app" : "site"}>
      {children}
    </PublicShell>
  );
}
