import type { Metadata } from "next";
import { LandingPage } from "@/components/landing/LandingPage";
import { APP_NAME } from "@/lib/brand";
import "./landing.css";

export const metadata: Metadata = {
  // Absolute: the layout's "%s · Zamor" template would double the name.
  title: { absolute: APP_NAME },
  description: `Know what training does to your body. Tell ${APP_NAME} about your session the way you'd tell a teammate.`,
};

/**
 * The public landing page (docs/DESIGN.md section 8). Prerendered statically: it reads no
 * cookies and calls no API on the server. Signed-in visitors are sent to /today by
 * `src/proxy.ts`.
 */
export default function RootPage() {
  return <LandingPage />;
}
