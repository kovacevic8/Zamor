import type { Metadata } from "next";
import { LandingPage } from "@/components/landing/LandingPage";
import { APP_NAME } from "@/lib/brand";
import { SITE_FONT_CLASS } from "@/lib/siteFonts";
import "./site.css";

export const metadata: Metadata = {
  // Absolute: the layout's "%s · Zamor" template would double the name.
  title: { absolute: APP_NAME },
  description: `Know what training does to your body. Tell ${APP_NAME} about your session the way you'd tell a teammate.`,
};

/**
 * The public landing page (docs/DESIGN.md section 8). It reads no cookies and calls no API on
 * the server; it is rendered per request only so the CSP nonce reaches its scripts (see
 * `src/app/layout.tsx`). Signed-in visitors are sent to /today by
 * `src/proxy.ts`.
 */
export default function RootPage() {
  return <LandingPage className={SITE_FONT_CLASS} />;
}
