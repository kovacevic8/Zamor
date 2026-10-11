/**
 * docs/SAFETY_AND_LANGUAGE.md: load is never "risk"; no diagnosis, injury prediction or alarm
 * framing, and no weight-loss or calorie wording (minors). The unit scan of the Phase 2 and 3
 * copy (`src/components/load/copy.test.tsx`), the landing scan and the e2e
 * `expectNoAlarmWording` match every string and rendered screen against it.
 *
 * A superset of the backend checker (`backend/app/safety/language.py`, "Checker rules" in the
 * safety doc), which only screens AI text; UI copy is held to the stricter rule:
 * - `risk` anywhere covers `injury_prediction` and `risk_framing` ("at/high/higher/increased/
 *   elevated risk"); `injur` covers the prevention promises; `diagnos` the diagnosis verbs.
 * - `overtrain`, `danger` (also "dangerous", "danger zone") and `red zone` as in the backend.
 * - `condition_name`: tendinitis, tendonitis, tendinopathy, stress fracture(s), impingement, and
 *   "tear" only as a noun after "a"/"the" (optionally "muscle"/"ligament"); the verb is fine.
 * - `diagnosis`: "you (likely/probably) have (a/an) tear/fracture/sprain/strain" (on their own,
 *   "strain" is a load metric and "sprain" a neutral history word, so neither is banned alone).
 * - `treatment_advice`: take/prescribe/dose of ibuprofen, NSAIDs, painkillers, medication, steroids.
 * - `advice`: "you should".
 * - Phase 4 additions (UI only, stricter than the checker): imbalance, overload, overuse,
 *   wear(s)/wearing/worn out.
 * - Phase 5 additions (sharing never pressures; docs/SAFETY_AND_LANGUAGE.md "Privacy"): "must
 *   share", "required to share" (and "have to share", "need to share").
 */
export const BANNED_WORDING = new RegExp(
  [
    "risk",
    "injur",
    "danger",
    "diagnos",
    "red[\\s-]?zone",
    "overtrain",
    "tendinitis",
    "tendonitis",
    "tendinopathy",
    "stress fractures?",
    "impingement",
    "\\b(?:a|the) (?:muscle |ligament )?tear\\b",
    "\\byou (?:likely |probably )?have (?:a |an )?(?:tear|fracture|sprain|strain)\\b",
    "\\b(?:take|prescribe|dose of) (?:ibuprofen|nsaids?|painkillers?|medication|steroids?)\\b",
    "\\byou should\\b",
    "prevent(?!Default)",
    "lose weight",
    "calorie",
    // Phase 4 (docs/LOAD_MODEL.md section 8.5, AC4.4): a side split is never an "imbalance" and
    // load is never "overload"/"overuse"; equipment copy never says gear (or a body) wears out.
    "imbalance",
    "overload",
    "overuse",
    "\\b(?:wears?|wearing|worn) out\\b",
    // Phase 5: sharing is always the athlete's choice; copy never says they must share.
    "\\bmust share\\b",
    "\\brequired to share\\b",
    "\\b(?:have|need) to share\\b",
  ].join("|"),
  "i",
);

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

/**
 * Ask Zamor's fixed health redirect (`HEALTH_REDIRECT_TEXT` in
 * `backend/app/parser/coach_qa/service.py`, docs/COACH_QA.md "Fixed texts"): safety-approved API
 * text whose "pain, injury or health questions" would trip the "injur" rule. Exempted exactly
 * like `SAFE_FALLBACK` (only this verbatim string); `phase6Fixtures.test.ts` reads the Python
 * source so a backend edit fails there. The UI never hardcodes it.
 */
export const HEALTH_REDIRECT_TEXT =
  "I can't help with pain, injury or health questions. A doctor, physio or other qualified professional is the right person to ask. I can answer questions about what you've logged.";

/** `text` without the two exempt API strings (`SAFE_FALLBACK`, `HEALTH_REDIRECT_TEXT`); nothing else changes. */
export function withoutApprovedApiText(text: string): string {
  return withoutSafeFallback(text).split(HEALTH_REDIRECT_TEXT).join(" ");
}
