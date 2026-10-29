/**
 * The landing page as a whole: structure and section order, axe, and the wording rules of
 * docs/SAFETY_AND_LANGUAGE.md on every string of the landing sources and on the rendered page
 * (no risk, injury, danger, diagnosis or alarm framing; no AI tips, memory, wearable or video
 * claims, nothing from the VITAL reference that Zamor does not do). Positioning (owner,
 * 2026-10-28): team coordination around the athlete; the page never says or implies that
 * everyone sees everything, every not-yet-built feature sits inside a "Coming in early access"
 * labelled element, the privacy sentences (the athlete chooses, can stop sharing, under-18
 * approval) are stated, anyone who supports an athlete can create an account, and the AI
 * organises while people decide.
 *
 * Changed requirement (owner direction 2026-10-28, docs/DESIGN.md section 8): the public site
 * shows NO load figures. The earlier tests that required "Estimated ... AU", confidence and
 * source on the hero card, the body map and the example-week phone screens now assert the
 * absence of load numbers, "AU", "est." and "Estimated" instead. This is a changed product
 * requirement, not a weakened test: the old visuals were removed from the page.
 */
import { render, screen, within } from "@testing-library/react";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { WAITLIST_COPY } from "@/lib/waitlist";
import { runAxe } from "@/test/axe";
import { BANNED_WORDING } from "@/test/wording";
import { COMING_LABEL, LANDING_COPY, PRIVACY_CONTACT_EMAIL } from "./copy";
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

/**
 * Wording that claims or implies that everyone sees everything (owner brief 2026-10-28, safety
 * review): sharing is the athlete's choice, per person and per category.
 */
const EVERYONE_SEES_EVERYTHING =
  /everyone (?:knows|sees|can see) everything|\b(?:knows?|sees?) everything\b|full visibility|\bsee all\b|nothing hidden|nothing is hidden/i;

/**
 * Load figures and estimate wording: none on the public site (owner direction 2026-10-28).
 * Units ("AU"), "est."/"Estimated"/"estimate", the session-RPE product, and the confidence and
 * source lines that only accompany a figure.
 */
const LOAD_FIGURES = /\bAU\b|\best\.|estimat|×\s*RPE|\bconfidence\b|Reported by you/i;

/**
 * AI claims the page must not make (owner direction 2026-10-28): accuracy figures, "smart coach",
 * prediction of injuries or performance, personalised training plans, diagnosis.
 */
const AI_OVERCLAIMS = /smart coach|accura|\d+\s?%|predict|personali[sz]ed|diagnos|optimi[sz]e/i;

/**
 * Features that are not built yet (docs/ROADMAP.md Phases 7b and 7c). Each string is rendered
 * text that must sit inside a `data-coming` element showing "Coming in early access".
 */
const COMING_FEATURES = [
  "Teams and organizations",
  "Athletic trainer",
  "Nutritionist",
  "Sport psychologist",
  "Shared notes from staff",
  "The physio shares a summary",
  "Shared a restriction summary",
  "Clinical notes stay clinical",
  "Joining is not sharing",
  "Staff log sessions too",
  "Everything in one",
  "Set-by-set lifts",
  "Your own health record",
  "These roles, and teams, are for athletes 18 and over.",
  "Team spaces, and inviting a whole squad",
  "Nutritionist, sport psychologist and athletic trainer roles",
  "Staff logging sessions, with the athlete asked for their own RPE",
  "Drafts for staff",
  "Drafts staff notes and follow-up tasks",
  "Answers from the whole record",
];

/** Words that only describe coming features: any rendered text using them must be inside a coming block. */
const COMING_ONLY_WORDING =
  /restriction summar|nutritionist|sport psycholog|athletic trainer|\bteams? and organi|timeline|set-by-set|health record|counted once|merg|psych|\bstaff\b|clinical note|your own RPE|own RPE|logs a (?:practice|session)|team spaces|squad|follow-up task|whole shared record/i;

/** Features that exist today: never inside a coming block. */
const LIVE_FEATURES = [
  "Coaches, physios and guardians",
  "Coach plans",
  "Weekly overview for coaches",
  "Plain-language logging",
  "Check-ins and soreness",
  "Training load",
  "From words to a log",
  "A weekly summary in words",
  "Coaches and S&C coaches",
  "Parents and guardians",
  "Send plan proposals the athlete accepts or declines",
  "Approve each coach or physio for an athlete under 18",
  "Ask Zamor",
  "Tennis in depth",
  "Export or delete",
  "The athlete logs",
  "The coach plans",
  "Per person, per category",
];

function expectInsideComingBlock(element: Element, what: string): void {
  const block = element.closest("[data-coming='true']");
  expect(block, `${what} must sit inside a "Coming in early access" block`).not.toBeNull();
  expect(block!.textContent, what).toContain(COMING_LABEL);
}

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
    const sharingCard = LANDING_COPY.product.cards.find((card) => card.title === "Coaches, physios and guardians")!.body;
    const perCategory = LANDING_COPY.trust.cards.find((card) => card.title === "Per person, per category")!.body;
    for (const text of [sharingCard, perCategory]) {
      expect(text).toMatch(/\bchoose\b|\bpick\b/i);
      expect(text).toContain("stop sharing");
    }
    expect(perCategory).toContain("Sharing is always your choice");
    expect(sharingCard).toContain("If you're under 18, a parent or guardian approves each coach or physio.");
    expect(LANDING_COPY.trust.cards.find((card) => card.title === "A parent or guardian approves")!.body).toBe(
      "If you're under 18, a parent or guardian approves each coach or physio.",
    );
    // Export is stated exactly.
    expect(LANDING_COPY.trust.cards.find((card) => card.title === "Export or delete")!.body).toBe(
      "Download everything you've logged as JSON or CSV files, get a PDF summary, or delete your account.",
    );
  });

  it("positions Zamor for every sport, tennis first (Phase 7)", () => {
    render(<LandingPage />);

    const hero = screen.getByRole("heading", { level: 1 }).closest("section")!;
    expect(within(hero).getByText("Early access · every sport, tennis first")).toBeInTheDocument();
    expect(within(hero).getByTestId("hero-sports")).toHaveTextContent(
      "Tennis, running, soccer, basketball, swimming, baseball, golf, volleyball and more.",
    );
    // The strip names every sport once (the second copy is decorative), tennis first.
    expect(LANDING_COPY.strip[0]).toBe("Tennis");
    expect(LANDING_COPY.strip).toEqual(expect.arrayContaining(["Running", "Soccer", "Basketball", "Swimming", "Baseball", "Golf", "Volleyball"]));
    expect(LANDING_COPY.strip).not.toContain("More sports later");
    expect(screen.getByText("Built for every sport, tennis first. Leave your email and we'll tell you when the beta opens. No spam.")).toBeInTheDocument();
    const copy = JSON.stringify(LANDING_COPY);
    expect(copy).not.toMatch(/starting with tennis players|tennis only|more sports later/i);
  });

  it("renders one h1, the section headings, the nav and the form", () => {
    render(<LandingPage />);

    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Your whole team, on the same page.");
    expect(screen.getByRole("heading", { level: 2, name: "Everyone who supports the athlete." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Each person adds what they know." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "It works because the athlete decides." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Everything in one timeline." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "For coaches, physios and parents." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "The AI organises. People decide." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "What you can use today." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Want to try it early?" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "It's not a doctor" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveAttribute("id", "main");

    const nav = screen.getByRole("navigation", { name: "Landing" });
    expect(within(nav).getByRole("link", { name: "Get early access" })).toHaveAttribute("href", "#early-access");
    expect(within(nav).getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "#privacy");
    expect(within(nav).getByRole("link", { name: "The team" })).toHaveAttribute("href", "#team");
    expect(within(nav).getByRole("link", { name: "How it works" })).toHaveAttribute("href", "#how-it-works");
    expect(within(nav).getByRole("link", { name: "AI" })).toHaveAttribute("href", "#ai");
    // Organisation over load (owner, 2026-10-28): no load link in the nav, no load section.
    expect(within(nav).queryByRole("link", { name: /load/i })).not.toBeInTheDocument();
    expect(document.getElementById("features")).toBeNull();
    // Section order: team and accounts first, then how it works, the AI, privacy, memory, the
    // live features, early access.
    const order = ["team", "accounts", "how-it-works", "ai", "privacy", "memory", "product", "early-access"];
    const sections = order.map((id) => document.getElementById(id));
    sections.forEach((section, index) => expect(section, order[index]).not.toBeNull());
    for (let i = 1; i < sections.length; i += 1) {
      expect(sections[i - 1]!.compareDocumentPosition(sections[i]!) & Node.DOCUMENT_POSITION_FOLLOWING, order[i]).toBeTruthy();
    }
    // Training load is the last card of the live features.
    expect(LANDING_COPY.product.cards.at(-1)!.title).toBe("Training load");

    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("I'm 13 or older")).toBeRequired();
    expect(screen.getByRole("button", { name: "Join" })).toBeInTheDocument();

    // The small print says what is stored, for how long, and (only once a contact is set) how to be removed sooner.
    const smallPrint = screen.getByTestId("small-print");
    expect(smallPrint).toHaveTextContent(
      "We store your email, your age confirmation, when you signed up and which link you came from, nothing else. We'll delete it once the beta opens.",
    );
    // Unset in tests (no NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL): the sentence is hidden, never a placeholder.
    expect(PRIVACY_CONTACT_EMAIL).toBeNull();
    expect(within(smallPrint).queryByRole("link")).not.toBeInTheDocument();
    expect(smallPrint).not.toHaveTextContent("To be removed sooner");
  });

  it("never claims or implies that everyone sees everything, and never that joining a team shares data", () => {
    const copy = JSON.stringify([LANDING_COPY, WAITLIST_COPY]);
    expect(copy).not.toMatch(EVERYONE_SEES_EVERYTHING);
    // The page's meta description (src/app/page.tsx) is public copy too; read from the source
    // because the route module pulls in next/font, which only runs in the Next build.
    const pageSource = readFileSync(join(__dirname, "..", "..", "app", "page.tsx"), "utf8");
    const description = /description: `([^`]*)`/.exec(pageSource)?.[1];
    expect(description).toBeTruthy();
    expect(description).not.toMatch(EVERYONE_SEES_EVERYTHING);
    expect(description).not.toMatch(BANNED_WORDING);
    // Membership is not consent (docs/ROADMAP.md Phases 7b-7f).
    expect(copy).not.toMatch(/joining (?:a|the) team (?:shares|gives|grants) (?!nothing)/i);
    expect(copy).toContain("Joining a team shares nothing");
    // Teams and the new roles are for adults (docs/ROADMAP.md Phases 7b-7f): stated plainly,
    // never softened to "at first".
    expect(LANDING_COPY.team.teams.body).toContain("For athletes 18 and over.");
    expect(LANDING_COPY.team.comingNote).toBe("These roles, and teams, are for athletes 18 and over.");
    expect(copy).not.toMatch(/at first/i);
    render(<LandingPage />);
    expect(document.body.textContent).not.toMatch(EVERYONE_SEES_EVERYTHING);
    // Psych notes: author and athlete only. Clinical notes: never to coaches.
    const psych = screen.getAllByText(/psych notes|Sport psychologist/i);
    expect(psych.length).toBeGreaterThanOrEqual(3);
    for (const text of screen.getAllByText(/psych notes/i)) {
      expect(text).toHaveTextContent("seen only by their author and the athlete");
    }
    expect(screen.getByText(/Clinical notes are never shown to coaches/)).toBeInTheDocument();
  });

  it("puts every not-yet-built feature inside a labelled Coming in early access block, and no live feature", () => {
    render(<LandingPage />);

    for (const feature of COMING_FEATURES) {
      const matches = screen.getAllByText(feature, { exact: false });
      expect(matches.length, feature).toBeGreaterThan(0);
      for (const element of matches) expectInsideComingBlock(element, feature);
    }
    // Any rendered text that names a coming-only feature is inside a coming block too.
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let checked = 0;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent ?? "";
      if (COMING_ONLY_WORDING.test(text)) {
        expectInsideComingBlock(node.parentElement!, text);
        checked += 1;
      }
    }
    expect(checked).toBeGreaterThan(10);
    // Every coming block shows the label as visible text.
    const blocks = document.querySelectorAll("[data-coming='true']");
    expect(blocks.length).toBeGreaterThanOrEqual(8);
    for (const block of blocks) expect(block.textContent).toContain(COMING_LABEL);
    // Features that exist today are stated plainly, never under the coming label.
    for (const feature of LIVE_FEATURES) {
      const element = screen.getAllByText(feature)[0]!;
      expect(element.closest("[data-coming='true']"), feature).toBeNull();
    }
    // The hero's example record: the athlete's log and the coach's proposal are live, the
    // physio's restriction summary is coming.
    const demo = screen.getByTestId("hero-demo");
    expect(within(demo).getByText(/Logged tennis practice/).closest("[data-coming='true']")).toBeNull();
    expect(within(demo).getByText(/Proposed Thursday's session/).closest("[data-coming='true']")).toBeNull();
    expectInsideComingBlock(within(demo).getByText(/Shared a restriction summary/), "hero restriction summary");
  });

  it("states the privacy sentences: the athlete decides and chooses, can stop sharing, under-18 approval", () => {
    render(<LandingPage />);

    const hero = screen.getByRole("heading", { level: 1 }).closest("section")!;
    expect(within(hero).getByText(/The athlete decides who sees what, person by person\./)).toBeInTheDocument();

    const privacy = document.getElementById("privacy")!;
    expect(privacy).toHaveTextContent("It works because the athlete decides.");
    expect(privacy).toHaveTextContent("Choose what each person sees, such as training, load or check-ins.");
    expect(privacy).toHaveTextContent("You can stop sharing at any time.");
    expect(privacy).toHaveTextContent("If you're under 18, a parent or guardian approves each coach or physio.");
    expect(privacy).toHaveTextContent("Private by default.");
    // These rows describe features that exist today.
    for (const title of ["Per person, per category", "A parent or guardian approves"]) {
      expect(within(privacy).getByRole("heading", { level: 3, name: title }).closest("[data-coming='true']")).toBeNull();
    }
  });

  it("shows no load figures, units or estimate wording anywhere on the page (changed requirement)", () => {
    // Owner direction 2026-10-28: no estimates or load numbers on the public site. This replaces
    // the tests that required "Estimated ... AU" on the hero card, the body map and the phone
    // screens; those visuals are no longer on the page.
    const copy = JSON.stringify([LANDING_COPY, WAITLIST_COPY]);
    expect(copy).not.toMatch(LOAD_FIGURES);
    render(<LandingPage />);
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(LOAD_FIGURES);
    expect(text).not.toMatch(/\d[\d,]*\s*AU\b/);
    // The load visuals are gone: no body map, no example-week screens, no heatmap table.
    expect(screen.queryByTestId("hero-load")).not.toBeInTheDocument();
    expect(document.querySelector("[data-region-id]")).toBeNull();
    expect(screen.queryAllByRole("figure")).toHaveLength(0);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(text).not.toMatch(/Example week/);
    // Load stays as one short mention, with no figure.
    expect(LANDING_COPY.product.cards.at(-1)!.body).toBe(
      "Training load per body region, with how each figure was calculated, and weekly trends.",
    );
    // The ticker's example entries are coordination by role, with no numbers.
    for (const item of LANDING_COPY.ticker.items) {
      expect(item).toMatch(/^(?:Athlete|Coach|S&C coach|Parent|Physio) · /);
      expect(item).not.toMatch(/\d/);
    }
  });

  it("says anyone who supports an athlete can create their own account, and what each can do today", () => {
    render(<LandingPage />);

    const accounts = document.getElementById("accounts")!;
    expect(within(accounts).getByTestId("accounts-body")).toHaveTextContent(
      "Anyone who supports an athlete can create their own Zamor account.",
    );
    expect(accounts).toHaveTextContent("One signup works for everyone");
    expect(accounts).toHaveTextContent("sees only what each athlete shares with them");
    expect(within(accounts).getByRole("link", { name: /Create an account/ })).toHaveAttribute("href", "/signup");
    // Live today: a coach sees shared categories, sends proposals, gets the weekly overview; a
    // parent approves a minor's coach or physio.
    for (const item of [
      "See the categories each athlete shares with you",
      "Send plan proposals the athlete accepts or declines",
      "Get a weekly overview of larger changes, for athletes who turn it on",
      "Approve each coach or physio for an athlete under 18",
    ]) {
      expect(within(accounts).getAllByText(item)[0]!.closest("[data-coming='true']"), item).toBeNull();
    }
    // The hero's line for supporters links to signup.
    const support = screen.getByTestId("hero-support");
    expect(support).toHaveTextContent("Coach, physio or parent? Create an account to support your athletes.");
    expect(within(support).getByRole("link")).toHaveAttribute("href", "/signup");
  });

  it("explains the AI truthfully: it organises and drafts, people decide and approve, no medical role", () => {
    const copy = JSON.stringify(LANDING_COPY);
    expect(copy).not.toMatch(AI_OVERCLAIMS);
    render(<LandingPage />);

    const ai = document.getElementById("ai")!;
    const principles = within(ai).getByTestId("ai-principles");
    expect(principles).toHaveTextContent("The AI organises and drafts; people decide.");
    expect(principles).toHaveTextContent("Nothing it drafts is saved without a person approving it.");
    expect(principles).toHaveTextContent("It is not a doctor and gives no medical advice.");
    expect(principles.closest("[data-coming='true']")).toBeNull();
    // Live: plain-language logging with review, the weekly summary with citations, Ask Zamor (opt-in).
    for (const title of ["From words to a log", "A weekly summary in words", "Ask Zamor"]) {
      expect(within(ai).getByRole("heading", { level: 3, name: title }).closest("[data-coming='true']"), title).toBeNull();
    }
    expect(ai).toHaveTextContent("you review and correct it before saving");
    expect(ai).toHaveTextContent("It stays off until you turn it on.");
    // Coming: staff drafts a person approves, answers from the whole record.
    for (const title of ["Drafts for staff", "Answers from the whole record"]) {
      expectInsideComingBlock(within(ai).getByRole("heading", { level: 3, name: title }), title);
    }
  });

  it("renders without banned wording and passes axe", async () => {
    const { container } = render(<LandingPage />);

    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).not.toMatch(OUT_OF_SCOPE_CLAIMS);
    expect(document.body.textContent).not.toMatch(LOAD_FIGURES);
    expect(await runAxe(container)).toHaveNoViolations();
    // Whole-page axe takes ~1 s alone but ~5x longer during the parallel suite run.
  }, 15_000);
});

describe("Landing footer and contact settings (build-time env)", () => {
  it("links the privacy notice and terms pages and hides Instagram when no handle is set", async () => {
    const { container } = render(<LandingFooter instagramHandle={null} />);
    // The tagline keeps "Not medical advice." verbatim.
    expect(screen.getByText("The athlete's training record, shared on their terms. Not medical advice.")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Footer" });
    expect(within(nav).getByRole("link", { name: "Privacy notice" })).toHaveAttribute("href", "/privacy");
    expect(within(nav).getByRole("link", { name: "Terms of use" })).toHaveAttribute("href", "/terms");
    expect(within(nav).queryByRole("link", { name: /Instagram/ })).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/@|INSTAGRAM|handle/i);
    expect(await runAxe(container)).toHaveNoViolations();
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
