import { describe, expect, it } from "vitest";
import { EVERYDAY_CATEGORIES } from "@/lib/sharing/copy";
import { everydayCategoriesFor } from "./SharingParts";

/** Phase 7 (AC7.2): the "Matches" opt-in is offered only to athletes whose sports have matches. */
describe("everydayCategoriesFor", () => {
  it("offers every everyday category with the matches capability", () => {
    expect(everydayCategoriesFor({ matches: true }, [])).toEqual(EVERYDAY_CATEGORIES);
  });

  it("drops matches without the capability", () => {
    expect(everydayCategoriesFor({ matches: false }, [])).toEqual(["training", "load"]);
    expect(everydayCategoriesFor({ matches: false }, ["training"])).toEqual(["training", "load"]);
  });

  it("keeps matches when it is already on, so an existing choice stays visible and can be turned off", () => {
    expect(everydayCategoriesFor({ matches: false }, ["matches"])).toEqual(EVERYDAY_CATEGORIES);
  });
});
