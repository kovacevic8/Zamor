/**
 * Display locale for every formatter (dates, weekdays, numbers).
 *
 * Decision (docs/PROGRESS.md, 2026-10-09): the UI formats with the **device locale**, which is
 * what `Intl` does when it is given `undefined`. Tests pin a locale explicitly so rendered strings
 * are the same on every machine: unit tests through `setLocaleOverride` (vitest.setup.ts), the
 * Playwright project through its `locale` option.
 */

let override: string | undefined;

/** The locale a formatter should use: an explicit one, else the test override, else the device's. */
export function resolveLocale(locale?: string): string | undefined {
  return locale ?? override;
}

/** Test seam only: pins every formatter to `locale` (`undefined` restores the device locale). */
export function setLocaleOverride(locale: string | undefined): void {
  override = locale;
}
