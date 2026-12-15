/**
 * `/?site=1`: the landing page for a signed-in visitor (the link on the app's logo). Without it,
 * `/` with the auth cookie goes to `/today` (`src/proxy.ts`).
 */
export const SITE_PARAM = "site";
export const SITE_HREF = `/?${SITE_PARAM}=1`;
