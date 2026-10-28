/**
 * Every user-facing string of the public website's landing page, in one module so the safety
 * review reads one file (docs/SAFETY_AND_LANGUAGE.md). The layout follows the VITAL marketing
 * reference (`design/vital/reference/website/landing.html`, docs/DESIGN.md section 8) with the
 * Zamor overrides: only what Zamor does today, every example number labelled "Example" and
 * every load number "Estimated"/"est." with AU, no named people. The form's own strings live in
 * `@/lib/waitlist` (`WAITLIST_COPY`); the phone visuals' screen labels are in `VISUAL_COPY` below.
 */
import { APP_NAME } from "@/lib/brand";

export const LANDING_COPY = {
  wordmark: APP_NAME,
  nav: {
    label: "Landing",
    howItWorks: "How it works",
    features: "Features",
    simpleDetailed: "Simple & detailed",
    privacy: "Privacy",
    login: "Log in",
    cta: "Get early access",
  },
  hero: {
    eyebrow: "Early access · every sport, tennis first",
    /** The H1: the last word is set in the heavier weight (one emphasised word). */
    titleStart: "Know what training does to your",
    titleAccent: "body.",
    body: `Tell ${APP_NAME} about your session the way you'd tell a teammate. It works out which body regions did the work and keeps a running estimate, so you can see when one area is carrying more than usual.`,
    /** Phase 7: the sports line under the paragraph; tennis first, then the others. */
    sports: "Tennis, running, soccer, basketball, swimming, baseball, golf, volleyball and more.",
    cta: "Get early access",
    secondary: "How it works",
  },
  /** The animated example card in the hero ("Autolog" in the reference). */
  demo: {
    label: "Example",
    mode: "Typed or spoken",
    transcript: ["Tennis", " for ", "80 minutes", ", pretty intense, ", "RPE 8", "."],
    fieldsLabel: "Understood",
    fields: [
      { name: "Sport", value: "Tennis" },
      { name: "Duration", value: "80 min" },
      { name: "Effort", value: "RPE 8" },
    ],
    formula: "80 min × RPE 8",
    loadLabel: "Estimated session load",
    load: "640",
    unit: "AU",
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
    lead: `${APP_NAME} is a training log for athletes. You describe a session in your own words, typed or spoken;`,
    leadMuted: "it records the session and estimates its load, for the whole body and for each of 16 body regions.",
  },
  how: {
    label: "02 / How it works",
    titleStart: "One sentence in, a structured",
    titleAccent: "session",
    titleEnd: "out.",
    steps: [
      { number: "01", title: "Describe", body: "Type or dictate the session the way you'd tell a teammate." },
      {
        number: "02",
        title: "Review",
        body: `${APP_NAME} shows what it understood and what it assumed. Correct any field before you save.`,
      },
      {
        number: "03",
        title: "Estimate",
        body: "Session load is minutes × effort (session RPE). It is spread across 16 body regions, and every number shows how it was calculated.",
      },
      {
        number: "04",
        title: "Compare",
        body: "Weekly trends compare each region with last week and with your 4-week average.",
      },
    ],
    card: {
      label: "Example · Tennis practice",
      duration: { name: "Duration", value: "90 min" },
      effort: { name: "Effort", value: "RPE 7" },
      load: { name: "Load", value: "Est. 630 AU" },
    },
  },
  features: {
    label: "03 / What it does",
    title: "What it actually does.",
    body: `No menus to fill in, no guessing which muscles a drill hits. Here's what ${APP_NAME} does with what you tell it.`,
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
  product: {
    label: "04 / In the app",
    titleStart: "Everything you log, in one",
    titleAccent: "record.",
    previous: "Show previous features",
    next: "Show next features",
    railLabel: `${APP_NAME} features`,
    cards: [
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
        title: "Tennis in depth",
        body: "Log matches and tournaments, and keep track of your rackets, strings and shoes.",
      },
      {
        title: "Imported data",
        body: "Import workouts, resting heart rate and sleep from an Apple Health export. Imported workouts count only after you confirm them.",
      },
      {
        title: `Ask ${APP_NAME}`,
        body: "Ask about what you've logged. Answers cite the sessions they used. It stays off until you turn it on.",
      },
      {
        title: "Coaches, physios and guardians",
        body: "Invite the people you train with and choose which categories each one sees. You can stop sharing at any time. If you're under 18, a parent or guardian approves each one.",
      },
    ],
  },
  sports: {
    label: "05 / Every sport",
    titleStart: "Built for every",
    titleAccent: "sport.",
    body: "Log any sport you train. Tennis goes deeper, with matches, tournaments and equipment.",
    listLabel: "Sports",
  },
  simpleDetailed: {
    label: "06 / Two views",
    title: "Simple or detailed.",
    simple: { title: "Simple", body: "For most days: one body map and what's carrying the most load." },
    detailed: {
      title: "Detailed",
      body: "For when you want to dig in: every region, every day, compared with last week.",
    },
  },
  trust: {
    label: "07 / Privacy",
    heading: "Private by default.",
    body: "Your training, check-ins and soreness log are visible only to you unless you invite someone and choose what they see.",
    cards: [
      {
        number: "01",
        tag: "Shows its guesses",
        title: "It shows its guesses",
        body: `If ${APP_NAME} isn't sure what a drill was, it says so. You can fix anything in a tap.`,
      },
      {
        number: "02",
        tag: "Private",
        title: "Your data is yours",
        body: "Private by default. You decide who sees what. We never sell data.",
      },
      {
        number: "03",
        tag: "Your call",
        title: "Share by category",
        body: "Invite a coach, physio or guardian and pick what each one sees, such as training, load or check-ins. You can stop sharing at any time. If you're under 18, a parent or guardian approves each one.",
      },
      {
        number: "04",
        tag: "Portable",
        title: "Export or delete",
        body: "Download everything you've logged as JSON or CSV files, get a PDF summary, or delete your account.",
      },
      {
        number: "05",
        tag: "Not medical",
        title: "It's not a doctor",
        body: "Load estimates help you plan training. They are not medical advice. If something hurts, talk to a physio or doctor.",
      },
    ],
  },
  earlyAccess: {
    label: "08 / Early access",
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
  howItWorks: "how-it-works",
  features: "features",
  product: "product",
  simpleDetailed: "simple-detailed",
  privacy: "privacy",
  earlyAccess: "early-access",
} as const;
