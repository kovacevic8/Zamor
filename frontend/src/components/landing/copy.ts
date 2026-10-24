/**
 * Every user-facing string of the landing page, from docs/DESIGN.md section 8 (the copy is
 * final; nothing here adds a claim). Phase 7 (docs/ROADMAP.md): the positioning is every sport,
 * tennis first, so the eyebrow, the sports line, the strip and the early-access intro name the
 * sports instead of "tennis first / more sports later". Kept in one module so the safety review reads one
 * file. The form's own strings live in `@/lib/waitlist` (`WAITLIST_COPY`); the phone visuals'
 * screen labels come from the design's app sections (5, 6, 7) via `visualCopy` below.
 */
import { APP_NAME } from "@/lib/brand";

export const LANDING_COPY = {
  /** Rendered upper case by CSS: "ZAMOR." */
  wordmark: `${APP_NAME}.`,
  nav: {
    label: "Landing",
    features: "Features",
    simpleDetailed: "Simple & detailed",
    privacy: "Privacy",
    cta: "Get early access",
  },
  hero: {
    eyebrow: "Early access · every sport, tennis first",
    /** The H1, rendered upper case by CSS; the second part is set in lime. */
    titleStart: "Know what",
    titleAccent: "training does to your body.",
    body: `Tell ${APP_NAME} about your session the way you'd tell a teammate. It works out which body regions did the work and keeps a running estimate, so you can see when one area is carrying more than usual.`,
    /** Phase 7: the sports line under the paragraph; tennis first, then the others. */
    sports: "Tennis, running, soccer, basketball, swimming, baseball, golf, volleyball and more.",
    cta: "Get early access",
    secondary: "How it works",
  },
  /** The lime strip (section 8.3). Rendered upper case by CSS. Phase 7: every sport, tennis first. */
  strip: ["Tennis", "Running", "Strength", "Soccer", "Basketball", "Swimming", "Baseball", "Softball", "Golf", "Volleyball", "Track & field", "Cycling"],
  features: {
    title: "What it actually does.",
    body: `No menus to fill in, no guessing which muscles a drill hits. Here's what ${APP_NAME} does with what you tell it.`,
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
  simpleDetailed: {
    title: "Simple or detailed.",
    simple: { title: "Simple", body: "For most days: one body map and what's carrying the most load." },
    detailed: {
      title: "Detailed",
      body: "For when you want to dig in: every region, every day, compared with last week.",
    },
  },
  trust: {
    /** Visually hidden section heading; the footer's "Privacy" link lands here. */
    heading: "Privacy",
    cards: [
      {
        number: "01",
        title: "It shows its guesses",
        body: `If ${APP_NAME} isn't sure what a drill was, it says so. You can fix anything in a tap.`,
      },
      {
        number: "02",
        title: "Your data is yours",
        body: "Private by default. You decide who sees what. We never sell data.",
      },
      {
        number: "03",
        title: "It's not a doctor",
        body: "Load estimates help you plan training. They are not medical advice. If something hurts, talk to a physio or doctor.",
      },
    ],
  },
  earlyAccess: {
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
  features: "features",
  simpleDetailed: "simple-detailed",
  privacy: "privacy",
  earlyAccess: "early-access",
} as const;
