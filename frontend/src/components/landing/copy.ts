/**
 * Every user-facing string of the public website's landing page, in one module so the safety
 * review reads one file (docs/SAFETY_AND_LANGUAGE.md). The layout follows the VITAL marketing
 * reference (`design/vital/reference/website/landing.html`, docs/DESIGN.md section 8) with the
 * Zamor overrides: every example labelled "Example", no named people.
 *
 * Positioning (owner, 2026-10-28): team coordination around the athlete and the people who
 * support them. Training load is one short supporting mention with no figures: the public site
 * shows no load numbers, units, estimate wording, confidence or source lines (owner direction
 * 2026-10-28, which replaces the earlier "Estimated ... AU" rule for this page). Truthful
 * availability: anything not built yet is a `coming` field (or an item with `coming: true`) and
 * renders inside a "Coming in early access" labelled element (`ComingBlock` in `Coming.tsx`);
 * `LandingPage.test.tsx` checks both. Sharing is always the athlete's choice, by category and
 * revocable; membership never shares data; nothing here says or implies that everyone sees
 * everything. The AI organises and drafts; people decide. The form's own strings live in
 * `@/lib/waitlist` (`WAITLIST_COPY`).
 */
import { APP_NAME } from "@/lib/brand";

/** The visible label on every not-yet-built feature (docs/DESIGN.md section 8). */
export const COMING_LABEL = "Coming in early access";

export const LANDING_COPY = {
  comingLabel: COMING_LABEL,
  nav: {
    label: "Landing",
    team: "The team",
    howItWorks: "How it works",
    ai: "AI",
    privacy: "Privacy",
    login: "Log in",
    cta: "Get early access",
  },
  hero: {
    eyebrow: "Early access · every sport, tennis first",
    /** The H1: the last word is set in the heavier weight (one emphasised word). */
    titleStart: "Your whole team, on the same",
    titleAccent: "page.",
    body: "The athlete and the people who support them, working from one shared record. The athlete decides who sees what, person by person.",
    /** Phase 7: the sports line under the paragraph; tennis first, then the others. */
    sports: "Tennis, running, soccer, basketball, swimming, baseball, golf, volleyball and more.",
    cta: "Get early access",
    secondary: "How it works",
    /** The line under the buttons, linking to /signup (accounts for everyone). */
    supportLead: "Coach, physio or parent?",
    supportLink: "Create an account to support your athletes.",
  },
  /**
   * The hero's example card: a short example of the shared record, by role, with no figures.
   * The athlete's log and the coach's proposal exist today; the physio's restriction summary is
   * Phase 7b and carries the coming label.
   */
  demo: {
    label: "Example",
    title: "Shared record",
    mode: "This week",
    athlete: {
      role: "Athlete",
      action: "Logged tennis practice",
      /** Typed or spoken; the recognised parts are highlighted in turn. */
      transcript: ["Tennis practice", ", ", "90 minutes", ", ", "pretty hard", "."],
      reviewed: "Reviewed and saved by the athlete",
    },
    coach: {
      role: "Coach",
      action: "Proposed Thursday's session",
      /** A fixed `ProposalTitle` (backend/app/schemas/planning.py), not serve-related. */
      detail: "Footwork and movement, 60 min · Accepted by the athlete",
    },
    coming: {
      role: "Physio",
      action: "Shared a restriction summary",
      detail: "“No serving until Friday.” The clinical note stays with the physio.",
    },
  },
  /** The ticker of example entries under the hero: what exists today, by role, no figures. */
  ticker: {
    label: "Example entries",
    pause: "Pause the example entries",
    play: "Play the example entries",
    items: [
      "Athlete · logged tennis practice",
      "Coach · proposed a footwork session · accepted",
      "Athlete · daily check-in",
      "S&C coach · proposed a strength session",
      "Parent · approved a coach",
      "Athlete · shared training with a physio",
      "Coach · weekly overview",
      "Athlete · stopped sharing check-ins",
    ],
  },
  /** The sports names (Phase 7: every sport, tennis first), shown in the "Every sport" band. */
  strip: ["Tennis", "Running", "Strength", "Soccer", "Basketball", "Swimming", "Baseball", "Softball", "Golf", "Volleyball"],
  idea: {
    label: "01 / The idea",
    lead: `${APP_NAME} is one shared record for an athlete and the people who support them. Each person adds what they know;`,
    leadMuted: "each one sees only what the athlete chooses to share with them.",
  },
  team: {
    label: "02 / The team",
    titleStart: "Everyone who supports the",
    titleAccent: "athlete.",
    body: "Invite the people you train with. Each one adds what they know and sees only the categories you choose to share with them.",
    liveLabel: "Today",
    live: [
      { role: "Athlete", note: "Logs sessions, check-ins and soreness, and decides who sees what" },
      { role: "Coach", note: "Proposes sessions you accept or decline" },
      { role: "S&C coach", note: "Proposes sessions you accept or decline" },
      { role: "Physio", note: "Sees the categories you share" },
      { role: "Parent or guardian", note: "For under-18s: approves each coach or physio" },
    ],
    coming: [
      { role: "Athletic trainer", note: "The same access a physio has" },
      { role: "Nutritionist", note: "Adds nutrition notes" },
      { role: "Sport psychologist", note: "Notes seen only by their author and the athlete" },
    ],
    comingNote: "These roles, and teams, are for athletes 18 and over.",
    teams: {
      title: "Teams and organizations",
      body: "One athlete account across more than one team. Joining a team shares nothing on its own. For athletes 18 and over.",
    },
  },
  /** Accounts for everyone (owner, 2026-10-28): one signup for athletes, staff and parents. */
  accounts: {
    label: "03 / Accounts for everyone",
    titleStart: "For coaches, physios and",
    titleAccent: "parents.",
    body: `Anyone who supports an athlete can create their own ${APP_NAME} account. One signup works for everyone: athletes, coaches, physios and parents use the same kind of account. A coach signs up to support their athletes and sees only what each athlete shares with them.`,
    cta: "Create an account",
    groups: [
      {
        title: "Coaches and S&C coaches",
        items: [
          "See the categories each athlete shares with you",
          "Send plan proposals the athlete accepts or declines",
          "Get a weekly overview of larger changes, for athletes who turn it on",
        ],
      },
      { title: "Physios", items: ["See the categories each athlete shares with you"] },
      { title: "Parents and guardians", items: ["Approve each coach or physio for an athlete under 18"] },
    ],
    coming: [
      "Team spaces, and inviting a whole squad",
      "Nutritionist, sport psychologist and athletic trainer roles",
      "Staff logging sessions, with the athlete asked for their own RPE",
    ],
  },
  how: {
    label: "04 / How it works",
    titleStart: "Each person adds what they",
    titleAccent: "know.",
    steps: [
      {
        number: "01",
        title: "The athlete logs",
        body: `Type or dictate a session in your own words. ${APP_NAME} shows what it understood and what it assumed, and you correct any field before saving.`,
        coming: false,
      },
      {
        number: "02",
        title: "The coach plans",
        body: "A coach or S&C coach proposes a session. The athlete accepts or declines it, and the week shows planned against actual.",
        coming: false,
      },
      {
        number: "03",
        title: "The physio shares a summary",
        body: "Instead of clinical notes, a physio shares a short restriction summary, such as “no serving until Friday”, with the people you've chosen. Coaches never see the clinical note.",
        coming: true,
      },
      {
        number: "04",
        title: "Each person stays current",
        body: "Each person sees the latest of what the athlete shares with them. A weekly overview for coaches lists the larger changes in training load, only for athletes who share load and turn it on.",
        coming: false,
      },
      {
        number: "05",
        title: "Staff log sessions too",
        body: "A coach or physio logs a practice or a lift session, and the athlete is asked for their own RPE. If the athlete logged it too, the two entries merge and count once.",
        coming: true,
      },
      {
        number: "06",
        title: "Shared notes from staff",
        body: "Staff add notes to the record. Who reads each note follows the athlete's sharing; psych notes are seen only by their author and the athlete.",
        coming: true,
      },
    ],
    /** The photo panel: what the athlete said, as fields; no figures beyond what they reported. */
    card: {
      label: "Example · The athlete's log",
      fields: [
        { name: "Sport", value: "Tennis" },
        { name: "Duration", value: "90 min" },
        { name: "Effort", value: "Hard" },
      ],
      note: "Reviewed by the athlete before saving",
    },
  },
  /** The AI system (owner, 2026-10-28): what it does today, what is coming, and its limits. */
  ai: {
    label: "05 / The AI",
    titleStart: "The AI organises. People",
    titleAccent: "decide.",
    body: `${APP_NAME}'s AI turns what people tell it into an organised record and drafts in words. It never decides anything for you.`,
    live: [
      {
        title: "From words to a log",
        body: "Type or say how a session went. The AI turns it into a structured log, shows what it assumed, and you review and correct it before saving.",
      },
      {
        title: "A weekly summary in words",
        body: "A short summary of your week that cites the sessions it used.",
      },
      {
        title: `Ask ${APP_NAME}`,
        body: "Ask about what you've logged. Answers cite their sources. It stays off until you turn it on.",
      },
    ],
    coming: [
      {
        title: "Drafts for staff",
        body: "Drafts staff notes and follow-up tasks. A person approves each one before anything is saved.",
      },
      {
        title: "Answers from the whole record",
        body: "Answers “when did I last…” from the whole shared record, keeping each person's view to what the athlete shares.",
      },
    ],
    principlesLabel: "Principles",
    principles: [
      "The AI organises and drafts; people decide.",
      "Nothing it drafts is saved without a person approving it.",
      "It is not a doctor and gives no medical advice.",
    ],
  },
  trust: {
    label: "06 / Privacy",
    titleStart: "It works because the athlete",
    titleAccent: "decides.",
    body: "Private by default. Your training, check-ins and soreness log are visible only to you until you invite someone and choose what they see. We never sell data.",
    cards: [
      {
        number: "01",
        tag: "Your call",
        title: "Per person, per category",
        body: `Choose what each person sees, such as training, load or check-ins. You can stop sharing at any time. Sharing is always your choice, and ${APP_NAME} never requires it.`,
        coming: false,
      },
      {
        number: "02",
        tag: "Under 18",
        title: "A parent or guardian approves",
        body: "If you're under 18, a parent or guardian approves each coach or physio.",
        coming: false,
      },
      {
        number: "03",
        tag: "Teams",
        title: "Joining is not sharing",
        body: "Joining a team shares nothing. Each person on it sees only what you share with them.",
        coming: true,
      },
      {
        number: "04",
        tag: "Clinical",
        title: "Clinical notes stay clinical",
        body: "Clinical notes are never shown to coaches. If you share restriction summaries with your coach, a physio can send them a short one, such as “no serving until Friday”. Psych notes are seen only by their author and the athlete. For athletes 18 and over.",
        coming: true,
      },
      {
        number: "05",
        tag: "Portable",
        title: "Export or delete",
        body: "Download everything you've logged as JSON or CSV files, get a PDF summary, or delete your account.",
        coming: false,
      },
      {
        number: "06",
        tag: "Not medical",
        title: "It's not a doctor",
        body: "Zamor helps you plan and coordinate training. It is not medical advice. If something hurts, talk to a physio or doctor.",
        coming: false,
      },
    ],
  },
  /** Phase 7c, all of it coming: the section renders inside one `ComingBlock`. */
  memory: {
    label: "07 / The athlete's memory",
    titleStart: "Everything in one",
    titleAccent: "timeline.",
    body: "Sessions, matches, check-ins, soreness, plans and the notes your team shares with you, in one searchable timeline. Each person only ever sees the parts you share with them.",
    items: [
      { title: "Set-by-set lifts", body: "Each set's reps and weight, with your best lifts over time." },
      { title: "Your own health record", body: "Appointments, notes and documents, private to you. For athletes 18 and over." },
    ],
    example: {
      label: "Example",
      entries: [
        { kind: "Practice", detail: "Logged by you" },
        { kind: "Check-in", detail: "Logged by you" },
        { kind: "Plan", detail: "Proposed by your coach · Accepted" },
        { kind: "Restriction summary", detail: "Shared by your physio" },
      ],
    },
  },
  /** Everything on this rail exists today; training load is the last card (organisation first). */
  product: {
    label: "08 / Available today",
    titleStart: "What you can use",
    titleAccent: "today.",
    previous: "Show previous features",
    next: "Show next features",
    railLabel: `${APP_NAME} features`,
    cards: [
      {
        title: "Coaches, physios and guardians",
        body: "Invite the people you train with and choose which categories each one sees. You can stop sharing at any time. If you're under 18, a parent or guardian approves each coach or physio.",
      },
      {
        title: "Coach plans",
        body: "A coach or S&C coach proposes a session and you accept or decline it. Accepted plans show planned against what you logged.",
      },
      {
        title: "Weekly overview for coaches",
        body: "Lists the larger changes in each athlete's training load against their own history, only for athletes who share load and turn it on.",
      },
      {
        title: "Plain-language logging",
        body: `Type or dictate a session. Review what ${APP_NAME} understood and correct any field before saving.`,
      },
      {
        title: "Check-ins and soreness",
        body: "A short daily wellness check-in and a soreness log. Both stay private unless you choose to share them.",
      },
      {
        title: `Ask ${APP_NAME}`,
        body: "Ask about what you've logged. Answers cite the sessions they used. It stays off until you turn it on.",
      },
      {
        title: "Tennis in depth",
        body: "Log matches and tournaments, and keep track of your rackets, strings and shoes.",
      },
      {
        title: "Training load",
        body: "Training load per body region, with how each figure was calculated, and weekly trends.",
      },
    ],
  },
  sports: {
    label: "09 / Every sport",
    titleStart: "Built for every",
    titleAccent: "sport.",
    body: "Log any sport you train. Tennis goes deeper, with matches, tournaments and equipment.",
    listLabel: "Sports",
  },
  earlyAccess: {
    label: "10 / Early access",
    title: "Want to try it early?",
    body: "Built for every sport, tennis first. Leave your email and we'll tell you when the beta opens. No spam.",
    emailLabel: "Email",
    ageLabel: "I'm 13 or older",
    submit: "Join",
    smallPrint: [
      "Works on iPhone and Android in the browser",
      "Beta date to be announced",
      "We store your email, your age confirmation, when you signed up and which link you came from, nothing else. We'll delete it once the beta opens.",
    ],
    /** Appended to the small print when `PRIVACY_CONTACT_EMAIL` is set: "To be removed sooner, email <address>." */
    removalNote: "To be removed sooner, email",
  },
  footer: {
    label: "Footer",
    tagline: "The athlete's training record, shared on their terms. Not medical advice.",
    copyright: `© 2026 ${APP_NAME}.`,
    privacyPolicy: "Privacy notice",
    terms: "Terms of use",
    /** Shown only when `NEXT_PUBLIC_INSTAGRAM_HANDLE` is set: "Instagram @<handle>". */
    instagram: "Instagram",
  },
} as const;

/**
 * Where an athlete writes to be removed from the waitlist before the beta opens: the build-time
 * `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL` (`@/lib/publicConfig`). Null when unset; the small print
 * then leaves the sentence out.
 */
export { PRIVACY_CONTACT_EMAIL } from "@/lib/publicConfig";

/** Section anchors shared by the nav, the hero buttons and the footer. */
export const LANDING_ANCHORS = {
  team: "team",
  accounts: "accounts",
  howItWorks: "how-it-works",
  ai: "ai",
  privacy: "privacy",
  memory: "memory",
  product: "product",
  earlyAccess: "early-access",
} as const;
