/** The token the iPhone app adds to its web view's user agent (`ios/Zamor/AppWebView.swift`). */
export const NATIVE_APP_USER_AGENT_TOKEN = "ZamorApp/";

/** True when the request comes from the Zamor iPhone app's web view. Styling only: never used for access. */
export function isNativeApp(userAgent: string | null | undefined): boolean {
  return typeof userAgent === "string" && userAgent.includes(NATIVE_APP_USER_AGENT_TOKEN);
}
