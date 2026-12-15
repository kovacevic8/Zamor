/**
 * The one effort scale of the app (docs/research/medical-biomechanics-review.md sections 2.6 and
 * 7, step 1): 0 to 10 with the verbal anchors of the modified Borg CR-10 scale used for session
 * RPE (Foster et al. 2001). The same anchors sit on every effort control: the chips on the
 * review, the RPE number fields and the imported-workout rating. Stored values are unchanged
 * (0 to 10, steps of 0.5 through the number fields); 6, 8 and 9 have no word on the published
 * scale and stay unlabelled.
 *
 * The wording is from memory of the published table and must be checked against the paper.
 */

export const EFFORT_SCALE_MIN = 0;
export const EFFORT_SCALE_MAX = 10;

/**
 * The chip that takes keyboard focus while no effort is chosen: the middle of the scale, so Tab
 * then Space never records 0 ("Rest", a zero-load activity) by accident.
 */
export const EFFORT_UNSELECTED_FOCUS = 5;

/** The verbal anchors by rating; 6, 8 and 9 are unlabelled. */
export const EFFORT_ANCHORS: Readonly<Record<number, string>> = {
  0: "Rest",
  1: "Very, very easy",
  2: "Easy",
  3: "Moderate",
  4: "Somewhat hard",
  5: "Hard",
  7: "Very hard",
  10: "Maximal",
};

/** The anchor word of a whole rating ("Very hard" for 7), or null for 6, 8, 9, half values and anything off the scale. */
export function effortAnchor(value: number): string | null {
  return EFFORT_ANCHORS[value] ?? null;
}

/** "0 Rest · 1 Very, very easy · 2 Easy · … · 10 Maximal": the anchors as one line, under every effort control. */
export const EFFORT_ANCHOR_LEGEND = Object.entries(EFFORT_ANCHORS)
  .map(([value, word]) => `${value} ${word}`)
  .join(" · ");

/** The validation message of the RPE number fields. */
export const EFFORT_RANGE_MESSAGE = "Effort goes from 0 (rest) to 10 (maximal).";
