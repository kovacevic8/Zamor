import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";

/**
 * Geist and Geist Mono for the public website only (landing, log in / sign up, legal pages):
 * the `geist` package ships the woff2 files and loads them through `next/font/local`, so they
 * are served from this origin (the CSP allows no third-party font host). Put this class on the
 * `[data-theme="site"]` wrapper; `src/app/site.css` reads `--font-geist-sans` and
 * `--font-geist-mono`. Phase 7b: the logged-in app (`[data-theme="app"]`, src/app/app.css) uses
 * the same two fonts.
 */
export const SITE_FONT_CLASS = `${GeistSans.variable} ${GeistMono.variable}`;
