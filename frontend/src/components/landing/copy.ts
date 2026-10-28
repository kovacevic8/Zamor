/**
 * Every user-facing string of the public website's landing page, in one module so the safety
 * review reads one file (docs/SAFETY_AND_LANGUAGE.md). The layout follows the VITAL marketing
 * reference (`design/vital/reference/website/landing.html`, docs/DESIGN.md section 8) with the
 * Zamor overrides: every example labelled "Example", every load number "Estimated"/"est." with
 * AU, no named people.
 *
 * Positioning (owner, 2026-10-28): team coordination around the athlete, with training load as
 * one supporting feature. Truthful availability: anything not built yet is a `coming` field (or
 * an item with `coming: true`) and renders inside a "Coming in early access" labelled element
 * (`ComingBlock` in `Sections.tsx`); `LandingPage.test.tsx` checks both. Sharing is always the
 * athlete's choice, by category and revocable; membership never shares data; nothing here says or
 * implies that everyone sees everything. The form's own strings live in `@/lib/waitlist`
 * (`WAITLIST_COPY`); the phone visuals' screen labels are in `VISUAL_COPY` below.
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
    privacy: "Privacy",
    features: "Training load",
    login: "Log in",
    cta: "Get early access",
  },
  hero: {
    eyebrow: "Early access · every sport, tennis first",
    /** The H1: the last word is set in the heavier weight (one emphasised word). */
    titleStart: "Your whole team, on the same",
    titleAccent: "page.",
    body: "The athlete and the people who support them, working from one shared record. The athlete decides who sees what.",
    /** Phase 7: the sports line under the paragraph; tennis first, then the others. */
    sports: "Tennis, running, soccer, basketball, swimming, baseball, golf, volleyball and more.",
    cta: "Get early access",
    secondary: "How it works",
  },
  /**
   * The hero's example card: a short example of the shared record. The athlete's log (with its
   * estimate) and the coach's proposal exist today; the physio's restriction summary is Phase 7b
   * and carries the coming label.
   */
  demo: {
    label: "Example",
    title: "Shared record",
    mode: "This week",
    athlete: {
      role: "Athlete",
      action: "Logged tennis practice",
      /** Typed or spoken; the recognised parts are highlighted in turn. */
      transcript: ["Tennis practice", ", ", "90 minutes", ", ", "RPE 7", "."],
    },
    loadLabel: "Estimated session load",
    formula: "90 min × RPE 7",
    load: "630",
    unit: "AU",
    coach: {
      role: "Coach",
      action: "Proposed Thursday's session",
      detail: "Serve and return, 60 min · Accepted by the athlete",
    },
    coming: {
      role: "Physio",
      action: "Shared a restriction summary",
      detail: "“No serving until Friday.” The clinical note stays with the physio.",
    },
  },
  /** The ticker of parsed example entries under the hero. Rendered upper case by CSS. */
  ticker: {
    label: "Example entries",
    pause: "Pause the example entries",
    play: "Play the example entries",
    items: [
      "Tennis · 80 min · RPE 8 → est. 640 AU",
      "Running · 45 min · RPE 6 → est. 270 AU",
      "Soccer · 90 min · RPE 7 → est. 630 AU",
      "Strength · 50 min · RPE 7 → est. 350 AU",
      "Swimming · 60 min · RPE 5 → est. 300 AU",
      "Basketball · 75 min · RPE 7 → est. 525 AU",
      "Volleyball · 90 min · RPE 6 → est. 540 AU",
      "Baseball · 120 min · RPE 4 → est. 480 AU",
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
    teams: {
      title: "Teams and organizations",
      body: "One athlete account across more than one team. Joining a team shares nothing on its own. For athletes 18 and over at first.",
    },
  },
  how: {
    label: "03 / How it works",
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
        body: "Instead of clinical notes, a physio shares a short restriction summary, such as “no serving until Friday”. Coaches never see the clinical note.",
        coming: true,
      },
      {
        number: "04",
        title: "Each person stays current",
        body: "Each person sees the latest of what the athlete shares with them. A coach's weekly overview lists the larger changes, for athletes who turn it on.",
        coming: false,
      },
      {
        number: "05",
        title: "Staff log sessions too",
        body: "A coach or physio logs a practice or a lift session, and the athlete is asked for their own RPE.",
        coming: true,
      },
      {
        number: "06",
        title: "Shared notes from staff",
        body: "Staff add notes to the record. Who reads each note follows the athlete's sharing; psych notes are seen only by their author and the athlete.",
        coming: true,
      },
    ],
    card: {
      label: "Example · The athlete's log",
      duration: { name: "Duration", value: "90 min" },
      effort: { name: "Effort", value: "RPE 7" },
      load: { name: "Load", value: "Est. 630 AU" },
    },
  },
  trust: {
    label: "04 / Privacy",
    titleStart: "It works because the athlete",
    titleAccent: "decides.",
    body: "Private by default. Your training, check-ins and soreness log are visible only to you until you invite someone and choose what they see. We never sell data.",
    cards: [
      {
        number: "01",
        tag: "Your call",
        title: "Per person, per category",
        body: "Choose what each person sees, such as training, load or check-ins. You can stop sharing at any time. Sharing is always your choice; a coach can never make it a condition.",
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
        body: "Clinical notes are never shown to coaches; a coach sees only the restriction summary a clinician chooses to share. Psych notes are seen only by their author and the athlete.",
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
        body: "Load estimates help you plan training. They are not medical advice. If something hurts, talk to a physio or doctor.",
        coming: false,
      },
    ],
  },
  /** Phase 7c, all of it coming: the section renders inside one `ComingBlock`. */
  memory: {
    label: "05 / The athlete's memory",
    titleStart: "Everything in one",
    titleAccent: "timeline.",
    body: "Sessions, matches, check-ins, soreness, plans and the notes your team shares with you, in one searchable timeline. Each person only ever sees the parts you share with them.",
    items: [
      { title: "Set-by-set lifts", body: "Each set's reps and weight, with your best lifts over time." },
      { title: "Your own health record", body: "Appointments, notes and documents, private to you." },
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
  features: {
    label: "06 / Training load",
    title: "Training load, estimated from what you log.",
    body: "Session load is minutes × effort (session RPE), spread across 16 body regions. Every number shows how it was calculated, and weekly trends compare each region with last week and your 4-week average.",
    /** Phase 7c (load from everyone's entries, duplicate merging): coming. */
    shared: {
      title: "Training load from every entry, counted once",
      body: `When a coach or physio logs a session, it counts once you add your own RPE. If you and your coach log the same practice, ${APP_NAME} suggests merging them, so it is counted once.`,
    },
    bodyMap: { eyebrow: "Body map", title: "Tap a region to see its estimate." },
    decode: {
      eyebrow: "AI decode",
      title: "Just describe your session.",
      body: `‘Two hours of tennis, ~80 serves, then deadlifts.’ That's enough. ${APP_NAME} splits it into movements and body parts, and tells you what it assumed so you can correct it.`,
    },
    tracked: {
      eyebrow: "Tracked",
      regions: "16",
      regionsLabel: "body regions, front & back",
      types: "9",
      typesLabel: "types of load per region",
    },
    heatmap: { eyebrow: "Weekly heatmap", title: "See where the week landed." },
    regions: { eyebrow: "Every region", title: "Every region, side by side." },
    drillIn: { eyebrow: "Drill in", title: "Tap a region to see why it's high." },
  },
  /** Everything on this rail exists today. */
  product: {
    label: "07 / Available today",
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
        body: "Lists the larger changes in each athlete's estimated load against their own history, only for athletes who share load and turn it on.",
      },
      {
        title: "Plain-language logging",
        body: `Type or dictate a session. Review what ${APP_NAME} understood and correct any field before saving.`,
      },
      {
        title: "Body-region load",
        body: "An estimated load for each of 16 body regions, with its confidence and a “How was this calculated?” breakdown.",
      },
      {
        title: "Weekly trends",
        body: "This week compared with last week and with your 4-week average, region by region.",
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
    ],
  },
  sports: {
    label: "08 / Every sport",
    titleStart: "Built for every",
    titleAccent: "sport.",
    body: "Log any sport you train. Tennis goes deeper, with matches, tournaments and equipment.",
    listLabel: "Sports",
  },
  earlyAccess: {
    label: "09 / Early access",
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
    tagline: "Estimated training load for athletes. Not medical advice.",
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

/** Screen labels inside the phone visuals, from the design's app sections. */
export const VISUAL_COPY = {
  today: { title: "Your body this week", overallLoad: "Overall load", weeklyTotal: "Weekly total" },
  decode: { title: "Decode session", breadcrumb: "Activity → Movements → Body parts → Load", notRecognised: "Not recognised yet" },
  heatmap: { title: "Trends", segment: "Week", legend: "Levels are relative to the largest cell in the grid." },
  regionList: { title: "Body load", listTitle: "All 16 regions" },
  regionDetail: { eyebrow: "Detailed", typeOfLoad: "Type of load", whatBuiltIt: "What built it" },
  /** Names the frames for assistive tech: "Example week: body map". */
  frames: {
    bodyMap: "body map",
    decode: "decode session",
    heatmap: "weekly heatmap",
    regionList: "region list",
    regionDetail: "region detail",
  },
} as const;

/** Section anchors shared by the nav, the hero buttons and the footer. */
export const LANDING_ANCHORS = {
  team: "team",
  howItWorks: "how-it-works",
  privacy: "privacy",
  memory: "memory",
  features: "features",
  product: "product",
  earlyAccess: "early-access",
} as const;
