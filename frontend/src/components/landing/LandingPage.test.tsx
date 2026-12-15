/**
 * The landing page as a whole: structure, the example labels on every figure and screenshot,
 * axe, and the wording rules of docs/SAFETY_AND_LANGUAGE.md on every
 * string of the landing sources and on the rendered page (no risk, injury, danger, diagnosis
 * or alarm framing; no AI tips, memory, wearable or video claims, nothing from the VITAL
 * reference that Zamor does not do).
 */
import { render, screen, within } from "@testing-library/react";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { WAITLIST_COPY } from "@/lib/waitlist";
import { runAxe } from "@/test/axe";
import { BANNED_WORDING } from "@/test/wording";
import { LANDING_COPY, PRIVACY_CONTACT_EMAIL } from "./copy";
import { EarlyAccess } from "./EarlyAccess";
import { LandingFooter } from "./LandingFooter";
import { LandingPage } from "./LandingPage";

/**
 * Claims the landing page must not make (docs/DESIGN.md section 8). Coaches, sharing and export
 * shipped in Phases 5 and 6 and the restyled page describes them, so they left this list; AI
 * tips, "remembers", wearables and video still do not exist. The second half is the VITAL
 * reference's own sections that Zamor does not have: food and meal logging, nutrients, body
 * scans, breathing, clubs and community, streaks, HRV claims, and the VITAL name itself.
 */
const OUT_OF_SCOPE_CLAIMS =
  /remembers|\btip\b|wearable|\bvideo\b|\bmeals?\b|\bfood\b|nutrient|\bscans?\b|breath|\bclubs?\b|communit|streak|\bhrv\b|\bvital\b/i;

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((entry) => {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) return walk(path);
    return /\.(ts|tsx)$/.test(entry) && !/\.test\.tsx?$/.test(entry) ? [path] : [];
  });
}

const LANDING_SOURCE_DIRS = [
  __dirname,
  join(__dirname, "..", "..", "lib", "demo"),
  join(__dirname, "..", "..", "lib", "waitlist"),
];

describe("LandingPage", () => {
  it("has no banned wording in any string of the landing sources, and no out-of-scope claims in the copy", () => {
    const files = LANDING_SOURCE_DIRS.flatMap(walk);
    expect(files.length).toBeGreaterThan(10);
    for (const file of files) {
      const source = readFileSync(file, "utf8");
      // Everything except comments: string literals, template literals and JSX text alike.
      const withoutComments = source.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
      expect(withoutComments, file).not.toMatch(BANNED_WORDING);
    }
    // The claims check runs on the copy itself (the source code legitimately says `export`).
    const copy = JSON.stringify([LANDING_COPY, WAITLIST_COPY]);
    expect(copy).not.toMatch(BANNED_WORDING);
    expect(copy).not.toMatch(OUT_OF_SCOPE_CLAIMS);
  });

  it("names no device, provider or import, never pressures sharing, and keeps sharing the athlete's choice", () => {
    const copy = JSON.stringify(LANDING_COPY);
    // Owner decision 2026-10-28: Zamor connects to no devices; the public site names no
    // provider and no imports.
    expect(copy).not.toMatch(/\bWHOOP\b|\bGarmin\b|Health Connect|Apple Health|wearable|import/i);
    // docs/SAFETY_AND_LANGUAGE.md "Privacy": sharing never pressures.
    expect(copy).not.toMatch(/coach can see everything|\brequired\b|must share/i);
    // Trimmed 2026-12-03 to one line per card; the three sharing facts each still stand once.
    const trust = (title: string) => LANDING_COPY.trust.cards.find((card) => card.title === title)!.body;
    expect(LANDING_COPY.trust.body).toBe("Nothing is visible to anyone until you share it. Sharing is always your choice.");
    expect(trust("Share by category")).toBe("You choose what each person sees. You can stop sharing at any time.");
    expect(trust("For parents and guardians")).toContain("If you're under 18, a parent or guardian approves each coach or physio.");
    expect(LANDING_COPY.product.cards.find((card) => card.title === "Coaches, physios and guardians")!.body).toMatch(/\bchoose\b/);
    // Export is stated shortly and truly: everything can be taken away, and the account deleted.
    expect(trust("Export or delete")).toBe("Download everything you've logged, or delete your account.");
  });

  it("positions Zamor for every sport, tennis first (Phase 7)", () => {
    render(<LandingPage />);

    const hero = screen.getByRole("heading", { level: 1 }).closest("section")!;
    expect(within(hero).getByText("Early access · every sport, tennis first")).toBeInTheDocument();
    // The sports line is the caption under the hero picture (design handoff 2026-12-01).
    expect(screen.getByTestId("hero-sports")).toHaveTextContent(/^No watch or sensor needed\.$/);
    // The strip names every sport once (the second copy is decorative), tennis first.
    expect(LANDING_COPY.strip[0]).toBe("Tennis");
    expect(LANDING_COPY.strip).toEqual(expect.arrayContaining(["Running", "Soccer", "Basketball", "Swimming", "Baseball", "Golf", "Volleyball"]));
    expect(LANDING_COPY.strip).not.toContain("More sports later");
    expect(screen.getByText("Leave your email and we'll tell you when the beta opens.")).toBeInTheDocument();
    // What "every sport" means, in one line: any sport can be logged; the region estimates cover the listed ones.
    expect(screen.getByText("Log any sport. Body-region estimates cover these today.")).toBeInTheDocument();
    // The untrue short forms the content review removed stay out.
    expect(JSON.stringify(LANDING_COPY)).not.toMatch(/works for any sport|across 21 body regions|compared with last week each day|Know what training does/i);
    const copy = JSON.stringify(LANDING_COPY);
    expect(copy).not.toMatch(/starting with tennis players|tennis only|more sports later/i);
  });

  it("renders one h1, the section headings, the nav and the form", () => {
    render(<LandingPage />);

    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "One record of your training, for you and the people you choose. Describe a session in a sentence. Zamor saves it and estimates its load.",
    );
    // Two-tone headings carry their grey line in the same heading (design handoff 2026-12-01).
    expect(screen.getByRole("heading", { level: 2, name: /^What it actually does\. / })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Simple or detailed." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: /^Want to try it early\? / })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "It's not a doctor" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveAttribute("id", "main");

    const nav = screen.getByRole("navigation", { name: "Landing" });
    // The pill sits beside the nav in the header; every "Get early access" goes to the form.
    const pills = screen.getAllByRole("link", { name: "Get early access" });
    expect(pills.length).toBeGreaterThan(1);
    for (const pill of pills) expect(pill).toHaveAttribute("href", "#early-access");
    expect(within(nav).getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    expect(within(nav).getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "#privacy");
    expect(document.getElementById("privacy")).not.toBeNull();
    expect(document.getElementById("early-access")).not.toBeNull();
    expect(document.getElementById("features")).not.toBeNull();
    expect(document.getElementById("simple-detailed")).not.toBeNull();
    // The header names two sections, the Science page and log in (2026-12-03).
    expect(within(nav).getAllByRole("link").map((link) => link.textContent)).toEqual(["Features", "Privacy", "How Zamor works", "Log in"]);
    expect(within(nav).getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science");

    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("I'm 13 or older")).toBeRequired();
    expect(screen.getByRole("button", { name: "Join" })).toBeInTheDocument();

    // The small print says what is stored, for how long, and (only once a contact is set) how to be removed sooner.
    const smallPrint = screen.getByTestId("small-print");
    expect(smallPrint).toHaveTextContent(
      "We store your email, your age confirmation, when you signed up and which link you came from, nothing else. We delete it after 180 days.",
    );
    // Unset in tests (no NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL): the sentence is hidden, never a placeholder.
    expect(PRIVACY_CONTACT_EMAIL).toBeNull();
    expect(within(smallPrint).queryByRole("link")).not.toBeInTheDocument();
    expect(smallPrint).not.toHaveTextContent("To be removed sooner");
  });

  // 2026-12-01: the page was rebuilt from the design handoff (design/zamor-handoff). The
  // interactive body map, the hero example card and the hand-built phones are gone, so their
  // assertions went with them; what they protected is asserted on what replaced them.
  it("labels every example figure: Est. and AU on the load, Example beside it, Example data on screenshots", () => {
    render(<LandingPage />);

    const figure = screen.getByText("Est. 630 AU", { selector: "b" });
    expect(figure.parentElement).toHaveTextContent("Example · tennis practice, 90 min × RPE 7");
    const card = screen.getByText("Tennis practice").closest(".card")!;
    expect(card).toHaveTextContent("Example");
    expect(card).toHaveTextContent("Est. 630 AU");
    // The two pictures whose screenshot numbers are prominent say they are example data.
    expect(screen.getAllByText("Example data")).toHaveLength(2);
    // No load number on the page goes without its unit.
    expect(document.body.textContent).not.toMatch(/\b630\b(?! AU)/);
  });

  it("shows the app only through real screenshots, each described in words, and marks stand-in pictures", () => {
    const { container } = render(<LandingPage />);

    const screens = Array.from(container.querySelectorAll<HTMLImageElement>(".ph img"));
    expect(screens.length).toBeGreaterThanOrEqual(8);
    const shown = new Set<string>();
    for (const image of screens) {
      const source = decodeURIComponent(image.getAttribute("src") ?? "");
      expect(source).toMatch(/\/img\/app\/(simple|detailed|body|review|voice|trends|checkin|session|ask|sharing)\.jpg/);
      shown.add(source.match(/(\w+)\.jpg/)![1]!);
      // A screenshot is content, not decoration: it says what the screen shows.
      expect((image.getAttribute("alt") ?? "").length).toBeGreaterThan(30);
    }
    expect([...shown].sort()).toEqual(["ask", "body", "checkin", "detailed", "review", "session", "sharing", "simple", "trends", "voice"]);
    // No picture is a labelled stand-in any more: the step pictures are illustrations, the cards show the app.
    expect(screen.queryAllByText(/Placeholder/)).toEqual([]);
  });

  it("keeps the method off the page and links to the Science page for it", () => {
    render(<LandingPage />);
    // The long explanations of the content review are gone from the page (owner 2026-12-03)...
    const text = document.body.textContent ?? "";
    for (const gone of [
      "No validated method exists for that split",
      "from hand-set weights for each activity that no sport scientist has reviewed yet",
      "A week in progress is not compared with full weeks",
      "The rolling averages are marked as still settling",
      "Not a fit if you want a training plan",
    ]) {
      expect(text).not.toContain(gone);
    }
    // ...and each place that had one links to the section of /science that holds it.
    const hrefs = screen.getAllByRole("link", { name: "How Zamor works" }).map((link) => link.getAttribute("href"));
    expect(hrefs).toEqual(expect.arrayContaining(["/science", "/science#session-load", "/science#limits", "/science#muscles-tendons"]));
    // The regional estimate is never described as a share of the session load (app-data-audit A1).
    expect(JSON.stringify(LANDING_COPY)).not.toMatch(/spread across|shared across/i);
    // The Detailed view's muscles and tendons are called what they are, in the short form too.
    expect(screen.getByRole("button", { name: /^Detailed/ })).toHaveTextContent("114 muscles and tendons, each an estimate.");
    // What Zamor does not do, as one statement signed by Zamor.
    const limits = screen.getByText("What Zamor does not do", { selector: "span" }).closest("figure")!;
    expect(limits).toHaveTextContent("“Zamor describes the training you logged. It is not a measurement, a forecast, a training plan or medical advice.”");
    // The counts are the knowledge base's (21 regions, 114 structures, 80 activities).
    const { tracked } = LANDING_COPY.features;
    expect([tracked.regions, tracked.structures, tracked.activities, tracked.weeks]).toEqual(["21", "114", "80", "4"]);
  });

  it("gives every block one short line: no paragraph of small print", () => {
    const { how, features, product, trust, sports, goodFit, simpleDetailed, idea, quote, hero } = LANDING_COPY;
    const words = (line: string) => line.split(" ").length;
    const lines = [
      hero.sports,
      idea.lead,
      idea.leadMuted,
      quote.lead,
      quote.muted,
      how.formula.body,
      sports.body,
      goodFit.body,
      simpleDetailed.simple.body,
      simpleDetailed.detailed.body,
      features.lede,
      ...how.steps.map((step) => step.body),
      ...product.cards.map((card) => card.body),
      ...[features.bodyMap, features.body3d, features.decode, features.voice, features.heatmap].map((tile) => tile.title),
      ...Object.entries(features.tracked).flatMap(([key, value]) => (key.endsWith("Label") ? [value] : [])),
    ];
    for (const line of lines) expect(words(line), line).toBeLessThanOrEqual(14);
    // The privacy cards may run a little longer: the under-18 rule is stated in full.
    for (const card of trust.cards) expect(words(card.body), card.body).toBeLessThanOrEqual(20);
    expect(words(trust.body)).toBeLessThanOrEqual(14);
  });

  it("keeps the review's order: definition, formula, limits and privacy before the screens", () => {
    const { container } = render(<LandingPage />);
    const text = container.textContent ?? "";
    const order = [
      "A training record for athletes",
      "Session load is minutes × effort.",
      "What it covers today",
      "What Zamor does not do",
      "Private by default.",
      "What it actually does.",
      "Simple or detailed.",
      "Who it is for",
      "Everything you log, in one record.",
      "Have questions?",
      "Want to try it early?",
    ].map((heading) => text.indexOf(heading));
    expect(order.every((index) => index >= 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);
  });

  it("names the six privacy rules", () => {
    expect(LANDING_COPY.trust.cards.map((card) => card.title)).toEqual([
      "Who sees what",
      "Share by category",
      "For parents and guardians",
      "A record of every view",
      "Export or delete",
      "It's not a doctor",
    ]);
  });

  it("asks six short questions, all shown; the method question is a link to the Science page", () => {
    render(<LandingPage />);
    const { items } = LANDING_COPY.faq;
    expect(items.map((item) => item.question)).toEqual([
      "Which sports can I log?",
      "Do I need a watch or a sensor?",
      "How are the numbers worked out?",
      "Who can see what I log?",
      "Is this medical advice?",
      "What happens after I ask for early access?",
    ]);
    for (const item of items) {
      expect(screen.getByText(item.question)).toBeInTheDocument();
      // One or two sentences.
      expect(item.answer.split(/[.?!](?:\s|$)/).filter(Boolean).length, item.answer).toBeLessThanOrEqual(2);
    }
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(screen.getByText(/^No, Zamor is a training record, not a medical device\. If something hurts, talk to a physio or doctor\.$/)).toBeInTheDocument();
    const method = screen.getByText("How are the numbers worked out?").closest("details")!;
    expect(within(method).getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science");
    expect(items.find((item) => item.question === "What happens after I ask for early access?")!.answer).toBe(
      "We email you when the beta opens, and you create your own account. We delete your entry after 180 days.",
    );
  });

  it("renders without banned wording and passes axe", async () => {
    const { container } = render(<LandingPage />);

    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).not.toMatch(OUT_OF_SCOPE_CLAIMS);
    expect(document.body.textContent).toContain("Estimated");
    // (No trailing \b: textContent joins "630 AU" to the next element's text.)
    expect(document.body.textContent).toMatch(/\d AU/);
    expect(await runAxe(container)).toHaveNoViolations();
    // Whole-page axe takes ~1 s alone but ~5x longer during the parallel suite run.
  }, 15_000);
});

describe("Landing footer and contact settings (build-time env)", () => {
  it("links the privacy notice and terms pages and hides Instagram when no handle is set", async () => {
    const { container } = render(<LandingFooter instagramHandle={null} />);
    const nav = screen.getByRole("navigation", { name: "Footer" });
    expect(within(nav).getByRole("link", { name: "Privacy notice" })).toHaveAttribute("href", "/privacy");
    expect(within(nav).getByRole("link", { name: "Terms of use" })).toHaveAttribute("href", "/terms");
    expect(within(nav).getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science");
    expect(within(nav).getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "#privacy");
    expect(within(nav).queryByRole("link", { name: /Instagram/ })).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/@|INSTAGRAM|handle/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("on another page, points its section links back at the landing page", () => {
    render(<LandingFooter instagramHandle={null} home="/" />);
    const nav = screen.getByRole("navigation", { name: "Footer" });
    expect(within(nav).getByRole("link", { name: "Features" })).toHaveAttribute("href", "/#features");
    expect(within(nav).getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/#privacy");
  });

  it("shows the Instagram account when a handle is configured", () => {
    render(<LandingFooter instagramHandle="zamor.app" />);
    const link = screen.getByRole("link", { name: "Instagram @zamor.app" });
    expect(link).toHaveAttribute("href", "https://www.instagram.com/zamor.app/");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("adds the removal sentence with a mailto link only when a privacy contact is configured", () => {
    const { unmount } = render(<EarlyAccess privacyContactEmail="privacy@zamor.app" />);
    const smallPrint = screen.getByTestId("small-print");
    expect(smallPrint).toHaveTextContent("To be removed sooner, email privacy@zamor.app.");
    expect(within(smallPrint).getByRole("link", { name: "privacy@zamor.app" })).toHaveAttribute(
      "href",
      "mailto:privacy@zamor.app",
    );
    unmount();

    render(<EarlyAccess privacyContactEmail={null} />);
    expect(screen.getByTestId("small-print")).not.toHaveTextContent("To be removed sooner");
  });
});
