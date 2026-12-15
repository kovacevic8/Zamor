import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import { muscleGroupsWith } from "@/test/muscleGroups";
import { MAPPED_REGION_IDS } from "./regions";
import {
  ANATOMY_CREDIT,
  DRAWN_STRUCTURE_NOTE,
  NOT_SHADED,
  NOT_SHADED_SENTENCE,
  NOT_SHADED_SHORT,
  NO_STRUCTURE_ESTIMATES_MESSAGE,
  SHADED_BY_GROUP_HEADING,
  SMALLEST_SHOWN_SHARE,
  anatomyValues,
  backOut,
  describeGroup,
  describeStructure,
  focusOnStructure,
  groupLevelText,
  rankStructures,
  regionsWithStructures,
  resolveFocus,
  structureKindTag,
  structureLevelWord,
  structureShareText,
  structureTooltip,
  structuresOfRegion,
  topGroups,
} from "./structureEstimates";
import { STRUCTURES } from "./structures";

/**
 * Engine 0.8.0 (docs/DESIGN.md 16.20): a structure is shaded by its muscle GROUP. The muscular
 * value per group, on a reference of 100 with 4 earlier weeks behind it. The knee group carries
 * one muscle (popliteus) beside two tendons and a fascia, so it shows both rules at once.
 */
const VALUES = { knee: 80, quadriceps: 62, hamstrings: 45, hip_flexors: 20, neck: 1 };
const GROUPS = muscleGroupsWith(VALUES, { reference: 100, weeks: 4 });
const QUADRICEPS = ["rectus_femoris", "vastus_lateralis", "vastus_medialis", "vastus_intermedius"];

describe("rankStructures", () => {
  it("gives every catalogue structure its group's share and level on the app's bands", () => {
    const scale = rankStructures(GROUPS, "ai_estimated");
    expect(scale.values).toHaveLength(STRUCTURES.length);
    expect(scale.groups).toBe(GROUPS);
    expect(scale.weeks).toBe(4);
    expect(scale.any).toBe(true);

    const level = (id: string) => scale.byId.get(id)?.level;
    // Every muscle of a group wears the group's estimate: no per-muscle number is left.
    for (const id of QUADRICEPS) {
      expect(scale.byId.get(id)).toMatchObject({ hasEstimate: true, shadeable: true, level: "high", regionName: "Quadriceps" }); // 62%: at least 50%
      expect(scale.byId.get(id)?.share).toBeCloseTo(0.62);
    }
    expect(level("popliteus")).toBe("very_high"); // 80%: at least 75%
    expect(level("semitendinosus")).toBe("moderate"); // 45%: at least 25%
    expect(level("psoas_major")).toBe("low"); // 20%
    expect(level("scalenes")).toBe("low"); // 1%: anything above zero
    expect(level("soleus")).toBe("rest");
    expect(scale.byId.get("soleus")).toMatchObject({ hasEstimate: false, shadeable: true, share: 0, confidence: null, source: null });
    // The removed per-structure fields are gone, not zeroed.
    expect(scale.byId.get("rectus_femoris")).not.toHaveProperty("value");
    expect(scale.byId.get("rectus_femoris")).not.toHaveProperty("shareOfRegion");
    expect(scale).not.toHaveProperty("reference");
  });

  it("never shades a tendon, fascia or ligament, whatever its group's estimate", () => {
    const scale = rankStructures(GROUPS, "ai_estimated");
    // The knee group is at 80%: its muscle is shaded, its tendons and fascia are not.
    for (const id of ["patellar_tendon", "quadriceps_tendon", "iliotibial_band"]) {
      expect(scale.byId.get(id)).toMatchObject({ hasEstimate: false, shadeable: false, share: 0, level: "rest", confidence: null, source: null });
    }
    for (const value of scale.values) {
      expect(value.shadeable).toBe(value.kind === "muscle");
      if (!value.shadeable) expect(value.hasEstimate).toBe(false);
    }
    // Even a group with every value: no non-muscle is ever shaded.
    const everything = rankStructures(muscleGroupsWith(Object.fromEntries(MAPPED_REGION_IDS.map((id) => [id, 50]))), "reported");
    expect(everything.values.filter((value) => value.kind !== "muscle").every((value) => !value.hasEstimate && value.share === 0)).toBe(true);
    expect(everything.values.filter((value) => value.kind === "muscle").every((value) => value.hasEstimate && value.share === 1)).toBe(true);
  });

  it("keeps the group's confidence and the muscle view's source on every shaded structure", () => {
    const scale = rankStructures(GROUPS, "ai_estimated");
    const shaded = scale.values.filter((entry) => entry.hasEstimate);
    expect(shaded.length).toBeGreaterThan(0);
    for (const value of shaded) {
      expect(value.confidence).toBe(0.3);
      expect(value.source).toBe("ai_estimated");
    }
    // The source is optional; the confidence still comes with the group.
    const unsourced = rankStructures(GROUPS);
    expect(unsourced.byId.get("rectus_femoris")).toMatchObject({ hasEstimate: true, confidence: 0.3, source: null });
  });

  it("never lets a share pass 100%: the reference is at least the week's own largest group", () => {
    const scale = rankStructures(muscleGroupsWith(VALUES, { reference: 40, weeks: 2 }), "reported");
    expect(scale.weeks).toBe(2);
    expect(scale.byId.get("popliteus")?.share).toBe(1);
    expect(scale.byId.get("rectus_femoris")?.share).toBeCloseTo(62 / 80);
    expect(Math.max(...scale.values.map((value) => value.share))).toBe(1);
  });

  it("falls back to the week's own largest group without a reference", () => {
    const scale = rankStructures(muscleGroupsWith(VALUES, { reference: null }), "reported");
    expect(scale.weeks).toBeNull();
    expect(scale.byId.get("popliteus")?.share).toBe(1);
    expect(scale.byId.get("rectus_femoris")?.share).toBeCloseTo(62 / 80);
  });

  it("is empty, not broken, without groups; a group the model has no structures for shades nothing", () => {
    for (const groups of [undefined, null, [], muscleGroupsWith({})]) {
      const scale = rankStructures(groups, null);
      expect(scale.any).toBe(false);
      expect(scale.values).toHaveLength(STRUCTURES.length);
      expect(scale.values.every((value) => !value.hasEstimate && value.level === "rest" && value.share === 0)).toBe(true);
    }
    expect(rankStructures(undefined).weeks).toBeNull();
    const unknown = rankStructures([{ ...GROUPS[0]!, id: "not_in_the_model" }], null);
    expect(unknown.values.every((value) => !value.hasEstimate)).toBe(true);
  });
});

describe("what is printed for a structure", () => {
  const scale = rankStructures(GROUPS, "ai_estimated");
  const of = (id: string) => {
    const value = scale.byId.get(id);
    if (!value) throw new Error(id);
    return value;
  };

  it("prints the group's share of the reference to the nearest 5%, never an AU figure", () => {
    expect(structureShareText(of("rectus_femoris"))).toBe("about 60%");
    expect(structureShareText(of("vastus_intermedius"))).toBe("about 60%");
    expect(structureShareText(of("semitendinosus"))).toBe("about 45%");
    expect(structureShareText(of("scalenes"))).toBe("under 5%");
    expect(structureShareText(of("soleus"))).toBeNull();
    expect(structureShareText(of("patellar_tendon"))).toBeNull();
    expect(structureLevelWord(of("rectus_femoris"))).toBe("High");
    expect(structureLevelWord(of("soleus"))).toBeNull();
    expect(structureLevelWord(of("patellar_tendon"))).toBeNull();
  });

  it("names a muscle with the group whose shade it wears, then the group's level and share", () => {
    expect(describeStructure(of("rectus_femoris"))).toBe("Rectus femoris: shaded as quadriceps, high, about 60%");
    expect(describeStructure(of("vastus_lateralis"))).toBe("Vastus lateralis: shaded as quadriceps, high, about 60%");
    expect(describeStructure(of("popliteus"))).toBe("Popliteus: shaded as knee, very high, about 80%");
    expect(describeStructure(of("scalenes"))).toBe("Scalenes: shaded as neck, low, under 5%");
    expect(describeStructure(of("soleus"))).toBe("Soleus: no estimate this week");
    expect(describeStructure(of("plantaris"))).toBe("Plantaris: no estimate this week");
    for (const value of scale.values) expect(describeStructure(value)).not.toMatch(/\bAU\b|confidence/i);
  });

  it("says a tendon, fascia or ligament is not shaded; the kind is said when the name does not say it", () => {
    expect(describeStructure(of("patellar_tendon"))).toBe("Patellar tendon: not shaded");
    expect(describeStructure(of("iliotibial_band"))).toBe("Iliotibial band, fascia: not shaded");
    expect(describeStructure(of("plantar_fascia"))).toBe("Plantar fascia: not shaded");
    expect(describeStructure(of("long_plantar_ligament"))).toBe("Long plantar ligament: not shaded");
    expect(describeStructure(of("achilles_tendon"))).toBe("Achilles tendon: not shaded");
    // No level and no percentage on anything that is not a muscle.
    for (const value of scale.values.filter((entry) => !entry.shadeable)) {
      expect(describeStructure(value)).toMatch(new RegExp(`: ${NOT_SHADED}$`));
      expect(describeStructure(value)).not.toMatch(/%|low|moderate|high/);
    }
  });

  it("tags tendons, fascia and ligaments, not muscles", () => {
    expect(structureKindTag(of("rectus_femoris"))).toBeNull();
    expect(structureKindTag(of("patellar_tendon"))).toBe("Tendon");
    expect(structureKindTag(of("iliotibial_band"))).toBe("Fascia");
    expect(structureKindTag(of("long_plantar_ligament"))).toBe("Ligament");
  });

  it("gives the viewer 0..1 per structure: the group's share on its muscles, 0 on everything unshaded", () => {
    const { values, labels } = anatomyValues(scale.values);
    expect(Object.keys(values)).toHaveLength(STRUCTURES.length);
    for (const id of QUADRICEPS) expect(values[id]).toBeCloseTo(0.62);
    expect(values.popliteus).toBeCloseTo(0.8);
    // A muscle whose group has any estimate is never drawn as "nothing".
    expect(values.scalenes).toBe(SMALLEST_SHOWN_SHARE);
    expect(values.soleus).toBe(0);
    expect(values.patellar_tendon).toBe(0);
    expect(values.iliotibial_band).toBe(0);
    expect(Object.values(values).every((value) => value >= 0 && value <= 1)).toBe(true);
    expect(labels.rectus_femoris).toBe("Rectus femoris · Quadriceps: High, about 60%");
    expect(labels.soleus).toBe("Soleus · No estimate this week");
    expect(labels.patellar_tendon).toBe("Patellar tendon · Not shaded");
    expect(structureTooltip(of("scalenes"))).toBe("Scalenes · Neck: Low, under 5%");
    expect(structureTooltip(of("iliotibial_band"))).toBe("Iliotibial band · Not shaded");
  });

  it("keeps what is printed inside the language rules, and short", () => {
    const copy = [DRAWN_STRUCTURE_NOTE, ANATOMY_CREDIT, NO_STRUCTURE_ESTIMATES_MESSAGE, NOT_SHADED, NOT_SHADED_SHORT, NOT_SHADED_SENTENCE, SHADED_BY_GROUP_HEADING];
    for (const text of copy) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/warning|advice/i);
    }
    // 2026-12-03: the method and its limits are on the Science page, not beside the body.
    expect(DRAWN_STRUCTURE_NOTE).toBe("Shape drawn by Zamor");
    expect(ANATOMY_CREDIT).toBe("3D anatomy: BodyParts3D, © The Database Center for Life Science, CC BY 4.0.");
    expect(NOT_SHADED_SENTENCE).toBe("Not shaded. The estimate covers muscle only.");
    expect(SHADED_BY_GROUP_HEADING).toBe("Shaded as its muscle group");
  });
});

describe("muscle groups", () => {
  it("names a group with its level in words first, then the share", () => {
    const by = (id: string) => GROUPS.find((row) => row.id === id)!;
    expect(describeGroup(by("knee"))).toBe("Knee: very high, about 80%");
    expect(describeGroup(by("quadriceps"))).toBe("Quadriceps: high, about 60%");
    expect(describeGroup(by("neck"))).toBe("Neck: low, under 5%");
    expect(describeGroup(by("calves"))).toBe("Calves: no estimate this week");
    expect(groupLevelText(by("quadriceps"))).toBe("High, about 60%");
    expect(groupLevelText(by("calves"))).toBeNull();
    expect(groupLevelText(null)).toBeNull();
    expect(groupLevelText(undefined)).toBeNull();
    for (const row of GROUPS) expect(describeGroup(row)).not.toMatch(/\bAU\b|confidence/i);
  });

  it("ranks the highest groups of the week, largest first, and never one without an estimate", () => {
    expect(topGroups(GROUPS, 3).map((row) => row.id)).toEqual(["knee", "quadriceps", "hamstrings"]);
    // Six by default; a week with fewer groups lists only those.
    expect(topGroups(GROUPS).map((row) => row.id)).toEqual(["knee", "quadriceps", "hamstrings", "hip_flexors", "neck"]);
    const many = muscleGroupsWith(Object.fromEntries(MAPPED_REGION_IDS.slice(0, 9).map((id, index) => [id, 10 + index])));
    expect(topGroups(many)).toHaveLength(6);
    expect(topGroups(muscleGroupsWith({}))).toEqual([]);
    expect(topGroups([])).toEqual([]);
  });
});

describe("regions and their rows", () => {
  const scale = rankStructures(GROUPS, "ai_estimated");

  it("lists a group's structures in the model's order: muscles first, then tendons, fascia and ligaments", () => {
    expect(structuresOfRegion(scale.values, "quadriceps").map((value) => value.id)).toEqual(QUADRICEPS);
    expect(structuresOfRegion(scale.values, "knee").map((value) => value.id)).toEqual(["popliteus", "patellar_tendon", "quadriceps_tendon", "iliotibial_band"]);
    expect(structuresOfRegion(scale.values, "nowhere")).toEqual([]);
    // The order does not depend on the week: no per-muscle value exists to sort by.
    const empty = rankStructures([], null);
    expect(structuresOfRegion(empty.values, "knee").map((value) => value.id)).toEqual(["popliteus", "patellar_tendon", "quadriceps_tendon", "iliotibial_band"]);
  });

  it("the rows of all regions are every structure, once", () => {
    const regions = regionsWithStructures(MAPPED_REGION_IDS);
    expect(regions).toHaveLength(21);
    const ids = regions.flatMap((id) => structuresOfRegion(scale.values, id).map((value) => value.id));
    expect(ids).toHaveLength(STRUCTURES.length);
    expect(new Set(ids).size).toBe(STRUCTURES.length);
  });
});

describe("focus: whole body, region, structure", () => {
  it("goes back out one step at a time", () => {
    const onMuscle = { region: "quadriceps", structure: "rectus_femoris" };
    const onRegion = backOut(onMuscle);
    expect(onRegion).toEqual({ region: "quadriceps", structure: null });
    const whole = backOut(onRegion);
    expect(whole).toEqual({ region: null, structure: null });
    expect(backOut(whole)).toEqual({ region: null, structure: null });
  });

  it("choosing a structure puts its region in focus", () => {
    expect(focusOnStructure("patellar_tendon")).toEqual({ region: "knee", structure: "patellar_tendon" });
    expect(focusOnStructure("not_in_the_model")).toBeNull();
  });

  it("drops a structure once another region, or the whole body, is in focus", () => {
    expect(resolveFocus("quadriceps", "rectus_femoris")).toEqual({ region: "quadriceps", structure: "rectus_femoris" });
    expect(resolveFocus("knee", "rectus_femoris")).toEqual({ region: "knee", structure: null });
    expect(resolveFocus(null, "rectus_femoris")).toEqual({ region: null, structure: null });
    expect(resolveFocus("knee", null)).toEqual({ region: "knee", structure: null });
  });
});
