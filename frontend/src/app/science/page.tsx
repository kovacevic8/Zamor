import type { Metadata } from "next";
import { cookies } from "next/headers";
import { SciencePage } from "@/components/science/SciencePage";
import { SCIENCE_COPY, SCIENCE_TITLE } from "@/components/science/copy";
import { SITE_FONT_CLASS } from "@/lib/siteFonts";
import { AUTH_COOKIE } from "@/proxy";
import "../site.css";
import "../landing.css";
import "./science.css";

export const metadata: Metadata = {
  title: SCIENCE_TITLE,
  description: SCIENCE_COPY.meta.description,
};

/**
 * The Science page: how each number is worked out, the evidence and the limits. Public: it is
 * not in the proxy's protected or signed-in-redirect lists (src/proxy.ts), so it opens signed
 * out and signed in alike. The session cookie's presence only picks the header's links ("Back
 * to the app" instead of "Log in"); nothing is read from the API.
 */
export default async function ScienceRoute() {
  const signedIn = (await cookies()).has(AUTH_COOKIE);
  return <SciencePage signedIn={signedIn} className={SITE_FONT_CLASS} />;
}
