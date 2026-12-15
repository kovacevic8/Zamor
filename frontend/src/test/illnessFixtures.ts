/**
 * Illness note fixtures, shaped exactly like the API (docs/API.md "Illness notes";
 * `backend/app/schemas/illness.py`, `backend/app/services/illness.py`). The labels, the fixed
 * sentence and the reason texts repeat the backend's; `illnessFixtures.test.ts` reads the Python
 * sources so a backend edit fails there. The stateful stand-ins live in `illnessEndpoints.ts`.
 */
import type { IllnessGuidance, IllnessNoteOut, IllnessOptionsResponse, IllnessSymptom } from "@/lib/api/types";

/** The same "today" as the recovery fixtures (`PHASE6_TODAY`), so notes fall in the 28-day window. */
export const ILLNESS_TODAY = "2026-10-11";

export const ILLNESS_OPTIONS_FIXTURE: IllnessOptionsResponse = {
  symptoms: [
    { id: "fever", label: "Fever" },
    { id: "sore_throat", label: "Sore throat" },
    { id: "cough", label: "Cough" },
    { id: "blocked_nose", label: "Blocked or runny nose" },
    { id: "chest_symptoms", label: "Chest symptoms" },
    { id: "breathless_at_rest", label: "Breathless at rest" },
    { id: "stomach", label: "Stomach upset" },
    { id: "aches", label: "Aches" },
    { id: "fatigue", label: "Unusually tired" },
    { id: "other", label: "Something else" },
  ],
  trained: [
    { id: "yes", label: "Trained as planned" },
    { id: "reduced", label: "Did less or changed it" },
    { id: "no", label: "Did not train" },
  ],
};

/** The backend's `GUIDANCE_MESSAGE` (`backend/app/services/soreness.py`), shared with the pain log. */
export const ILLNESS_GUIDANCE_MESSAGE =
  "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it.";

/** The backend's `SYMPTOM_REASON_TEXT`, in `GUIDANCE_SYMPTOMS` order. */
export const ILLNESS_REASON_TEXT: ReadonlyArray<readonly [IllnessSymptom, string]> = [
  ["fever", "You ticked: fever."],
  ["chest_symptoms", "You ticked: chest symptoms."],
  ["breathless_at_rest", "You ticked: breathless at rest."],
];

/** The stored symptom order (the backend's `ILLNESS_SYMPTOMS`). */
export const ILLNESS_SYMPTOM_ORDER = ILLNESS_OPTIONS_FIXTURE.symptoms.map((option) => option.id as IllnessSymptom);

/** What `evaluate_guidance` answers for one note's ticks. */
export function illnessGuidance(symptoms: readonly IllnessSymptom[]): IllnessGuidance {
  const details = ILLNESS_REASON_TEXT.filter(([symptom]) => symptoms.includes(symptom)).map(([symptom, text]) => ({ code: `symptom:${symptom}`, text }));
  return {
    show: details.length > 0,
    reasons: details.map((detail) => detail.code),
    reason_details: details,
    message: details.length > 0 ? ILLNESS_GUIDANCE_MESSAGE : null,
  };
}

export const ILLNESS_IDS = {
  cold: "1a000000-0000-4000-8000-000000000001",
  fever: "1a000000-0000-4000-8000-000000000002",
} as const;

/** Two notes inside the 28 days ending `ILLNESS_TODAY`: one without guidance, one with. Oldest first. */
export function seededIllnessNotes(): IllnessNoteOut[] {
  return [
    { id: ILLNESS_IDS.cold, date: "2026-10-05", symptoms: ["sore_throat", "cough"], trained: "reduced", note: null, guidance: illnessGuidance(["sore_throat", "cough"]) },
    { id: ILLNESS_IDS.fever, date: "2026-10-06", symptoms: ["fever", "aches"], trained: "no", note: "Stayed in bed.", guidance: illnessGuidance(["fever", "aches"]) },
  ];
}
