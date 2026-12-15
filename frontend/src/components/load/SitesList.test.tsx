import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { SiteSummary } from "@/lib/api/types";
import { SITES_CAPTION, SITES_HEADING, weekSites } from "@/lib/load/sites";
import { SCIENCE_LINK_LABEL } from "@/lib/load/method";
import { runAxe } from "@/test/axe";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { SitesList } from "./SitesList";

const SITES = weekSites(WEEKLY_LOAD_FIXTURE);
/** The level words of the load scale: none may appear beside a count. */
const LEVEL_WORDS = /\b(Very high|High|Moderate|Low|None)\b/i;

function renderList(sites: readonly SiteSummary[] = SITES) {
  return render(
    <main>
      <SitesList sites={sites} />
    </main>,
  );
}
const factText = (key: string) => document.querySelector<HTMLElement>(`[data-fact-key="${key}"]`)?.textContent;

describe("SitesList (joints, tendons and bone)", () => {
  it("lists each site by name under the heading, with what the list is", () => {
    renderList();
    const list = screen.getByRole("region", { name: SITES_HEADING });
    expect(list).toHaveAttribute("data-testid", "sites-list");
    expect(within(list).getByRole("heading", { level: 2, name: "Joints, tendons and bone" })).toBeInTheDocument();
    expect(within(list).getByText(SITES_CAPTION)).toBeInTheDocument();
    expect(within(list).getAllByRole("heading", { level: 3 }).map((heading) => heading.textContent)).toEqual(["Shoulder and elbow (racket arm)", "Wrist", "Knee (front)"]);
    expect([...list.querySelectorAll<HTMLElement>("[data-site-id]")].map((site) => site.dataset.siteId)).toEqual(["shoulder_elbow", "wrist", "knee"]);
    expect(list.querySelectorAll("[data-fact-key]")).toHaveLength(SITES.reduce((sum, site) => sum + site.facts.length, 0));
    expect(within(list).getByRole("link", { name: SCIENCE_LINK_LABEL })).toHaveAttribute("href", "/science#joints-tendons-bone");
  });

  it("prints each count with where it comes from in words and last week beside it", () => {
    renderList();
    expect(factText("serves_counted")).toBe("Serves counted: 190 serves (you stated) · last week 150 serves");
    expect(factText("court_minutes")).toBe("Court minutes: 150 min (from your log) · last week 120 min");
    // A last week of zero is a count; a last week that was not logged says so.
    expect(factText("serve_overhead_minutes")).toBe("Minutes of serve and overhead practice: 25 min (from your log) · last week 0 min");
    expect(factText("running_distance")).toBe("Running distance: 5.2 km (from your log) · last week not logged");
    expect(factText("hard_lower_body_strength_sets")).toBe("Hard lower-body strength sets: 4 sets (from your log) · last week not logged");
    for (const fact of document.querySelectorAll<HTMLElement>("[data-fact-key]")) {
      expect(fact.textContent).toMatch(/\((you stated|estimated|from your log)\)/);
      expect(["stated", "estimated", "logged"]).toContain(fact.dataset.basis);
    }
  });

  it("says 'about' on an estimated count, this week and last week, and on no other", () => {
    renderList();
    expect(factText("match_serves_estimated")).toBe("Match serves estimated from sets: about 120 serves (estimated) · last week about 90 serves");
    const facts = [...document.querySelectorAll<HTMLElement>("[data-fact-key]")];
    const withAbout = facts.filter((fact) => /\babout\b/.test(fact.textContent));
    expect(withAbout.map((fact) => fact.dataset.factKey)).toEqual(["match_serves_estimated"]);
    expect(facts.filter((fact) => fact.dataset.basis === "estimated").map((fact) => fact.dataset.factKey)).toEqual(["match_serves_estimated"]);
  });

  it("prints a profile answer in words, with no number and no last week", () => {
    renderList();
    expect(factText("backhand")).toBe("Backhand: Two-handed (you stated)");
    expect(factText("playing_hand")).toBe("Playing hand: Right (you stated)");
    for (const key of ["backhand", "playing_hand"]) {
      expect(factText(key)).not.toMatch(/\d|last week|two_handed/);
    }
  });

  it("carries no level, share, colour or bar: a count is what was done, not an estimate", () => {
    const { container } = renderList();
    const list = screen.getByTestId("sites-list");
    expect(list.textContent).not.toMatch(LEVEL_WORDS);
    expect(list.textContent).not.toMatch(/%/);
    expect(list.textContent).not.toMatch(/\bAU\b/);
    expect(list.textContent).not.toMatch(/confidence/i);
    // No comparison word between this week and last week: two numbers side by side. Checked on
    // what the component writes around the API's label (a label may name a body part: "lower-body").
    for (const fact of list.querySelectorAll<HTMLElement>("[data-fact-key]")) {
      const label = fact.firstElementChild?.textContent ?? "";
      expect(label.length).toBeGreaterThan(1);
      expect(fact.textContent.slice(label.length)).not.toMatch(/\b(more|less|above|below|up|down|higher|lower|than|change)\b/i);
    }
    // Nothing of the load scale: no level attribute, tick, pill, bar or level colour.
    expect(container.querySelector("[data-level]")).toBeNull();
    expect(container.querySelector(".app-level-tick, .app-structure-track, .app-structure-fill, .app-heat-scale, [role=progressbar], [role=meter]")).toBeNull();
    expect(container.querySelector('[class*="level-"], [class*="load-level"], [class*="bg-level"], [class*="text-level"]')).toBeNull();
    for (const node of container.querySelectorAll<HTMLElement>("[style]")) {
      expect(node.getAttribute("style")).not.toMatch(/--level|--load|background/);
    }
    expect(container.querySelector("button")).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
  });

  it("renders nothing when there are no sites", () => {
    const { container } = render(<SitesList sites={[]} />);
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByTestId("sites-list")).not.toBeInTheDocument();
    expect(screen.queryByText(SITES_HEADING)).not.toBeInTheDocument();
  });

  it("shows whatever the API names: an unknown site, unit and answer, still without a level", () => {
    renderList([
      {
        id: "achilles",
        name: "Achilles tendon",
        facts: [
          { key: "jumps", label: "Jumps counted", value: 1250, unit: "jumps", basis: "stated", previous_week_value: 1 },
          { key: "one_serve", label: "Serves counted", value: 1, unit: "serves", basis: "stated", previous_week_value: 2 },
          { key: "shoe", label: "Shoe", value: "clay_court", unit: null, basis: "stated", previous_week_value: null },
        ],
      },
    ]);
    expect(screen.getByRole("heading", { level: 3, name: "Achilles tendon" })).toBeInTheDocument();
    expect(factText("jumps")).toBe("Jumps counted: 1,250 jumps (you stated) · last week 1 jumps");
    expect(factText("one_serve")).toBe("Serves counted: 1 serve (you stated) · last week 2 serves");
    expect(factText("shoe")).toBe("Shoe: clay court (you stated)");
    expect(document.querySelector("[data-level]")).toBeNull();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderList();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
