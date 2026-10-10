/**
 * docs/SAFETY_AND_LANGUAGE.md: load is never "risk"; no diagnosis, injury prediction or alarm
 * framing, and no weight-loss or calorie wording (minors). The unit scan of the Phase 2 and 3
 * copy (`src/components/load/copy.test.tsx`) matches every string and rendered screen against it.
 */
export const BANNED_WORDING =
  /risk|injur|danger|diagnos|red[\s-]?zone|overtrain|tendinitis|tendinopathy|prevent(?!Default)|lose weight|calorie/i;

/**
 * The one API-authored string the wording guards exempt (docs/PROGRESS.md Decisions
 * 2026-10-10, Phase 3 T5a): the backend's `SAFE_FALLBACK` (`backend/app/safety/language.py`),
 * the safety-approved text that replaces any AI output the checker rejects. Its pointer to a
 * professional for "pain or injury questions" would trip the frontend's "injur" rule, so the
 * unit scan and the e2e `expectNoAlarmWording` remove exactly this string, and nothing else,
 * before matching. `wording.test.ts` reads the Python source so a backend edit fails here.
 * Test-only: the UI never hardcodes it, it renders whatever the API sends.
 */
export const SAFE_FALLBACK =
  "I can't phrase that answer safely. Here is the underlying data instead; for pain or injury questions, please talk to a qualified professional.";

/** `text` with every occurrence of the exact `SAFE_FALLBACK` string removed (nothing else changes). */
export function withoutSafeFallback(text: string): string {
  return text.split(SAFE_FALLBACK).join(" ");
}
