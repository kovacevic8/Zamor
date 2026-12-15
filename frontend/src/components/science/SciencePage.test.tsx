/**
 * The Science page (`/science`): the one place for the method, the evidence and the limits.
 * Checked here: its structure and the section ids other screens link to, that its figures match
 * the code they describe, the BodyParts3D attribution, the wording rules of
 * docs/SAFETY_AND_LANGUAGE.md, and axe.
 */
import { render, screen, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { LEVEL_THRESHOLDS, LOAD_LEVELS, LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import { runAxe } from "@/test/axe";
import { BANNED_WORDING } from "@/test/wording";
import { SCIENCE_ANCHORS, SCIENCE_COPY, SCIENCE_LEVELS, SCIENCE_LINK_LABEL, SCIENCE_PATH, scienceHref } from "./copy";
import { SciencePage } from "./SciencePage";

const ROOT = join(__dirname, "..", "..", "..");
// 2026-12-04 (DESIGN 16.20): two sections added for the site counts and the pain log.
const IDS = ["session-load", "body-regions", "muscles-tendons", "joints-tendons-bone", "pain-log", "levels", "trends", "limits", "sources"];

describe("SciencePage", () => {
  it("has a big title, a one-line summary and the nine sections under their ids, in order", () => {
    const { container } = render(<SciencePage />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^Science$/);
    expect(screen.getByText("How each number is worked out, what it rests on, and where it stops.")).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveAttribute("id", "main");

    expect(Object.values(SCIENCE_ANCHORS)).toEqual(IDS);
    const sections = Array.from(container.querySelectorAll("main section[id]")).map((section) => section.id);
    expect(sections).toEqual(IDS);
    expect(screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual([
      "Session load",
      "Body regions",
      "Muscle groups on the body",
      "Joints, tendons and bone",
      "Pain log and check-in",
      "Levels",
      "Trends",
      "Limits",
      "Sources",
    ]);
    // The contents list links to every section.
    const toc = screen.getByRole("navigation", { name: "On this page" });
    expect(within(toc).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(IDS.map((id) => `#${id}`));
    // Every section opens with one short line.
    for (const section of [...SCIENCE_COPY.sections, SCIENCE_COPY.sources]) {
      expect(section.lead.split(" ").length, section.lead).toBeLessThanOrEqual(12);
      expect(screen.getByText(section.lead)).toBeInTheDocument();
    }
  });

  it("builds the links other screens use", () => {
    expect(SCIENCE_PATH).toBe("/science");
    expect(SCIENCE_LINK_LABEL).toBe("How Zamor works");
    expect(scienceHref()).toBe("/science");
    expect(scienceHref(SCIENCE_ANCHORS.musclesTendons)).toBe("/science#muscles-tendons");
  });

  it("states session load with its worked example, unit and source", () => {
    render(<SciencePage />);
    const section = document.getElementById("session-load")!;
    expect(section).toHaveTextContent("Published method");
    expect(section).toHaveTextContent("Minutes × how hard it felt, out of 10.");
    expect(section).toHaveTextContent("session RPE (rating of perceived exertion)");
    expect(section).toHaveTextContent("arbitrary units (AU)");
    expect(section).toHaveTextContent("Foster and colleagues in 2001");
    // 90 × 7 = 630, labelled as an example, and spoken as one sentence.
    const { minutes, effort, load } = SCIENCE_COPY.example;
    expect(Number(minutes.value) * Number(effort.value)).toBe(Number(load.value));
    expect(within(section).getByText("Example")).toBeInTheDocument();
    expect(within(section).getByText("Example: tennis practice, 90 minutes times an effort rating of 7 is an estimated 630 AU.")).toBeInTheDocument();
  });

  it("says what the two estimates of Zamor's own are and are not", () => {
    render(<SciencePage />);
    const regions = document.getElementById("body-regions")!;
    expect(regions).toHaveTextContent("for 21 body regions");
    expect(regions).toHaveTextContent("It does not add up to your session load, and it is not a measurement.");
    expect(regions).toHaveTextContent("No sport scientist has reviewed the weights yet.");
    expect(regions).toHaveTextContent("It adds nothing to the region estimates.");
    const structures = document.getElementById("muscles-tendons")!;
    // Engine 0.8.0 (DESIGN 16.20): the body is shaded by muscle group, from the muscular estimate
    // only; the per-structure split is gone, so the text about its 114 shares went with it.
    expect(structures).toHaveTextContent("The body is shaded by muscle group, from muscular work only.");
    expect(structures).toHaveTextContent("Only the muscular part of the region estimate is drawn.");
    expect(structures).toHaveTextContent("A single muscle has no number of its own.");
    expect(structures).toHaveTextContent("No validated method exists for splitting training load between the muscles of a group");
    expect(structures).toHaveTextContent("Tendons, fascia and ligaments are named in the 3D model but never shaded.");
    expect(structures).toHaveTextContent("does not show the 3D muscle model");
    // The serve's published activation order, as a sentence with its source.
    expect(structures).toHaveTextContent(
      "pectoralis major and subscapularis were the most active shoulder muscles, ahead of serratus anterior and latissimus dorsi (Ryu and colleagues, 1988, as cited in Kovacs and Ellenbecker, 2011)",
    );
    expect(JSON.stringify(SCIENCE_COPY)).not.toMatch(/split between 114|share of its region/i);
    // The regional estimate is never described as a share of the session load (app-data-audit A1).
    expect(JSON.stringify(SCIENCE_COPY)).not.toMatch(/spread across|shared across|share of (?:the|your) session load/i);
  });

  it("says the joint, tendon and bone sites are counts, never a level", () => {
    render(<SciencePage />);
    const sites = document.getElementById("joints-tendons-bone")!;
    expect(sites).toHaveTextContent("Counts of what you logged, never a level or a colour.");
    expect(sites).toHaveTextContent("stated by you, taken from your log, or estimated");
    expect(sites).toHaveTextContent("A count has no level, no shade and no limit.");
    expect(sites).toHaveTextContent("Volume load is in kilograms and is not part of the load in AU.");
    expect(scienceHref(SCIENCE_ANCHORS.jointsTendonsBone)).toBe("/science#joints-tendons-bone");
  });

  it("writes out the pain log's rules with the backend's own thresholds and its fixed sentence", () => {
    render(<SciencePage />);
    const pain = document.getElementById("pain-log")!;
    expect(pain).toHaveTextContent("one of 18 body areas");
    expect(pain).toHaveTextContent("0 (none) to 10 (worst imaginable)");
    expect(pain).toHaveTextContent("It never asks for or names a cause, and it is never drawn on the muscle estimate.");
    expect(pain).toHaveTextContent("Soreness on its own never shows it.");
    expect(pain).toHaveTextContent("once 14 of them are logged");
    // The numbers in the rules paragraph are the service's constants, and the sentence is its message.
    const service = readFileSync(join(ROOT, "..", "backend", "app", "services", "soreness.py"), "utf8");
    const constant = (name: string) => Number(service.match(new RegExp(`^${name} = (\\d+)`, "m"))![1]);
    expect(constant("STATEMENT_WINDOW_DAYS")).toBe(14);
    expect(constant("RATED_HIGH_THRESHOLD")).toBe(7);
    expect(constant("SEVERAL_DAYS")).toBe(3);
    expect(constant("CHANGED_TRAINING_ENTRIES")).toBe(2);
    expect(constant("LONG_SPAN_DAYS")).toBe(21);
    expect(constant("LONG_SPAN_ENTRIES")).toBe(3);
    expect(pain).toHaveTextContent(
      "you could not train once, or reduced training twice, in the last 14 days; you ticked one of the six things in the last 14 days; you logged pain on 3 or more days this week; you logged pain at least 3 times over more than 3 weeks; or you rated pain 7 or more this week",
    );
    expect(service.replace(/"\s*\n\s*"/g, "")).toContain("worth having checked by a qualified professional, such as a physio or doctor");
    expect(pain).toHaveTextContent("worth having checked by a qualified professional, such as a physio or doctor");
    expect(scienceHref(SCIENCE_ANCHORS.painLog)).toBe("/science#pain-log");
  });

  it("shows the five levels with the names and steps the app uses, compared with the athlete only", () => {
    render(<SciencePage />);
    expect(SCIENCE_LEVELS.map((level) => level.name)).toEqual(LOAD_LEVELS.map((level) => LOAD_LEVEL_LABELS[level]));
    expect(SCIENCE_LEVELS.slice(2).map((level) => level.from)).toEqual(
      [LEVEL_THRESHOLDS.moderate, LEVEL_THRESHOLDS.high, LEVEL_THRESHOLDS.very_high].map((share) => `from ${String(share * 100)}%`),
    );
    const scale = screen.getByRole("list", { name: "The five levels, as a share of your own highest region" });
    expect(within(scale).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "None0",
      "Lowabove 0",
      "Moderatefrom 25%",
      "Highfrom 50%",
      "Very highfrom 75%",
    ]);
    const levels = document.getElementById("levels")!;
    expect(levels).toHaveTextContent("your highest region in the shown week or in the logged weeks among the four before it");
    expect(levels).toHaveTextContent("never compared with other athletes");
    expect(levels).toHaveTextContent("shades of one colour, from faint for None to strong for Very high");
    expect(levels).not.toHaveTextContent(/\bred\b|green|warning/i);
  });

  it("draws the level scale in the app's own one-hue load colours", () => {
    const app = readFileSync(join(ROOT, "src", "app", "app.css"), "utf8");
    const science = readFileSync(join(ROOT, "src", "app", "science", "science.css"), "utf8");
    for (const level of ["rest", "low", "moderate", "high", "very-high"]) {
      const colour = app.match(new RegExp(`--load-${level}: (#[0-9a-f]{6});`))![1]!;
      expect(science).toContain(`.z.sci .lv-${level}{--lv:${colour}}`);
    }
  });

  it("describes the trends and the days without a session", () => {
    render(<SciencePage />);
    const trends = document.getElementById("trends")!;
    expect(trends).toHaveTextContent("A week still in progress is not compared with full weeks.");
    expect(trends).toHaveTextContent("a 7-day and a 28-day weighted average");
    expect(trends).toHaveTextContent("Until you have 42 days of data (six weeks) they are marked “Still settling”.");
    // Engine 0.8.0: the averages skip a day that was not logged (LOAD_MODEL 6.6).
    expect(trends).toHaveTextContent("The rolling averages skip a day that was not logged and count a rest day as zero.");
    expect(trends).toHaveTextContent("These are counts, with no target.");
    expect(trends).toHaveTextContent("A day you did not log is shown as “Not logged”, not as a rest day.");
    expect(trends).toHaveTextContent("Zamor does not use it.");
  });

  it("lists what Zamor does not do and where to go when something hurts", () => {
    render(<SciencePage />);
    const limits = document.getElementById("limits")!;
    expect(within(limits).getAllByRole("listitem").map((item) => item.textContent!.split(".")[0])).toEqual([
      "No measurement of your body",
      "No forecast",
      "No training prescription",
      "No medical advice",
    ]);
    expect(limits).toHaveTextContent("If something hurts, talk to a physio or doctor.");
  });

  it("cites published references with how much was read, names what is not validated, and credits BodyParts3D", () => {
    render(<SciencePage />);
    const sources = document.getElementById("sources")!;
    const { references, model } = SCIENCE_COPY.sources;
    expect(references.map((reference) => reference.citation.split(" ")[0])).toEqual(["Foster", "Haddad", "Arney", "Williams", "Impellizzeri", "Moussa", "Verheul", "Kovacs"]);
    // Only references the research files cite (docs/research/), by their first author and year.
    const research = ["athlete-load-monitoring-evidence.md", "evidence-followup-verification.md", "medical-biomechanics-review.md"]
      .map((file) => readFileSync(join(ROOT, "..", "docs", "research", file), "utf8"))
      .join("\n");
    for (const reference of references) {
      const [author, year] = [reference.citation.split(/[ ,]/)[0]!, reference.citation.match(/\b(19|20)\d\d\b/)![0]];
      expect(research, reference.citation).toMatch(new RegExp(`${author}[^\\n]*${year}`));
      expect(sources).toHaveTextContent(reference.citation);
    }
    expect(within(sources).getAllByText("Abstract only")).toHaveLength(2);
    expect(sources).toHaveTextContent("Zamor's own, not validated");
    expect(sources).toHaveTextContent("The weights that link each activity to body regions.");
    // The attribution BodyParts3D asks for, as in public/models/LICENSE.txt.
    const licence = readFileSync(join(ROOT, "public", "models", "LICENSE.txt"), "utf8").replace(/\s+/g, " ");
    expect(licence).toContain(model.attribution.replace("©", "(c)"));
    expect(licence).toContain(model.licenceUrl);
    expect(sources).toHaveTextContent(`“${model.attribution}”`);
    expect(within(sources).getByRole("link", { name: "BodyParts3D licence" })).toHaveAttribute("href", model.licenceUrl);
    expect(sources).toHaveTextContent("Changes made: meshes simplified, merged and relabelled as 114 structures; coordinates converted.");
  });

  it("offers the public links signed out and the way back into the app signed in", () => {
    const { unmount } = render(<SciencePage />);
    const banner = screen.getByRole("banner");
    expect(within(banner).getByRole("link", { name: "Zamor, home" })).toHaveAttribute("href", "/");
    expect(within(banner).getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    expect(within(banner).getByRole("link", { name: "Get early access" })).toHaveAttribute("href", "/#early-access");
    expect(within(screen.getByRole("navigation", { name: "Footer" })).getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/#privacy");
    unmount();

    render(<SciencePage signedIn />);
    const signedIn = screen.getByRole("banner");
    expect(within(signedIn).getByRole("link", { name: "Back to the app" })).toHaveAttribute("href", "/");
    expect(within(signedIn).queryByRole("link", { name: "Log in" })).not.toBeInTheDocument();
    expect(within(signedIn).queryByRole("link", { name: "Get early access" })).not.toBeInTheDocument();
    // `/` alone would send a signed-in visitor to the app, so the site links carry `?site=1`.
    expect(within(signedIn).getByRole("link", { name: "Zamor, home" })).toHaveAttribute("href", "/?site=1");
    expect(within(screen.getByRole("navigation", { name: "Footer" })).getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/?site=1#privacy");
  });

  it("has no banned wording in its copy or on the page, and passes axe", async () => {
    expect(JSON.stringify(SCIENCE_COPY)).not.toMatch(BANNED_WORDING);
    const source = readFileSync(join(__dirname, "copy.ts"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
    expect(source).not.toMatch(BANNED_WORDING);
    const { container } = render(<SciencePage />);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  }, 15_000);
});
