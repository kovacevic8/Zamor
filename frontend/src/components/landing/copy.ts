/**
 * Every user-facing string of the public website's landing page, in one module so the safety
 * review reads one file (docs/SAFETY_AND_LANGUAGE.md). The layout follows the VITAL marketing
 * reference (`design/vital/reference/website/landing.html`, docs/DESIGN.md section 8) with the
 * Zamor overrides: only what Zamor does today, every example number labelled "Example" and
 * every load number "Estimated"/"est." with AU, no named people. Since 2026-12-03 (owner: "too
 * much information written and added in small text") every block carries a short headline and at
 * most one short line; the method, the evidence and the limits live on the Science page
 * (`/science`, `@/components/science`), which the page links to. Nothing here may claim what the
 * content review removed as untrue. No device, provider or file source is named (owner decision
 * 2026-10-28). The form's own strings live in `@/lib/waitlist` (`WAITLIST_COPY`).
 */
import { SCIENCE_LINK_LABEL, SCIENCE_PATH } from "@/components/science/copy";
import { APP_NAME } from "@/lib/brand";

export const LANDING_COPY = {
  /** The black bar above the header: one link to the early-access form. */
  announce: "Join the early-access list",
  nav: {
    label: "Landing",
    features: "Features",
    privacy: "Privacy",
    /** The link to the Science page (`/science`), where the method, the evidence and the limits live. */
    science: SCIENCE_LINK_LABEL,
    login: "Log in",
    menu: "Menu",
    /** The wordmark is a link to the top of the page. */
    home: `${APP_NAME}, back to top`,
    cta: "Get early access",
  },
  hero: {
    eyebrow: "Early access · every sport, tennis first",
    /** The H1: what Zamor is and who it is for. The auth pages' photo panel sets the last word heavier. */
    titleStart: "One record of your training, for you and the people you",
    titleAccent: "choose.",
    /** The grey second line of the H1: the input, then what Zamor does with it. */
    titleMuted: `Describe a session in a sentence. ${APP_NAME} saves it and estimates its load.`,
    /** The picture behind the phone in the hero. */
    mediaAlt: "Rolling green and gold grassland hills in low evening sun",
    /** Labels a screenshot whose numbers are example data. */
    exampleData: "Example data",
    shotAlt: `The Today screen of the ${APP_NAME} app in the Simple view: the week's estimated total in AU above a 3D figure coloured by body region, beside the four regions carrying the most.`,
    /** The caption under the hero picture. */
    sports: "No watch or sensor needed.",
  },
  /** The sports and training types that have activities in the knowledge base, tennis first. */
  strip: ["Tennis", "Running", "Strength", "Soccer", "Basketball", "Swimming", "Baseball", "Softball", "Golf", "Volleyball", "Conditioning", "Mobility"],
  /** The centred statement that opens the first black band: what Zamor is, in two short sentences. */
  idea: {
    lead: "A training record for athletes and the people who support them.",
    leadMuted: `You describe each session. ${APP_NAME} structures it and estimates its load.`,
    cta: SCIENCE_LINK_LABEL,
    /** Text alternatives of the four step pictures. */
    alts: {
      describe: "A sound wave in purple and peach light above three lines of text taking shape",
      review: "A phone lying on a wooden bench beside a racket grip and a water bottle",
      estimate: "A dial of purple and peach light with a soft glow around the point it has reached",
      compare: "Five bars of light, four purple and one brighter, crossed by a dashed line",
    },
  },
  how: {
    titleStart: "One sentence in, a structured",
    titleAccent: "session",
    titleEnd: "out.",
    /** One short line per step; the method is on the Science page. */
    steps: [
      { number: "01", title: "Describe", body: "Type or say what you did and how hard it felt." },
      { number: "02", title: "Review", body: `Check what ${APP_NAME} understood. Nothing is saved until you confirm.` },
      { number: "03", title: "Estimate", body: "Session load is minutes × effort, in arbitrary units (AU)." },
      { number: "04", title: "Compare", body: "Each week against your own earlier weeks. Never against another athlete." },
    ],
    /** The band beside the court picture: the formula, one example, and the link to the method. */
    formula: {
      title: "Session load is minutes × effort.",
      body: "A published method. Body-region levels are a separate estimate.",
      value: "Est. 630 AU",
      caption: "Example · tennis practice, 90 min × RPE 7",
      cta: SCIENCE_LINK_LABEL,
      alt: "An empty red clay tennis court seen from straight above, set at an angle, with the long shadow of the net",
      tags: ["Example", "90 min × RPE 7"],
      cardTitle: "Tennis practice",
      cardTag: "Example",
    },
    card: {
      duration: { name: "Duration", value: "90 min" },
      effort: { name: "Effort", value: "RPE 7" },
      load: { name: "Load", value: "Est. 630 AU" },
    },
  },
  features: {
    title: "What it actually does.",
    /** The four figures in the dashed row: what the estimates cover today (counts from the knowledge base). */
    tracked: {
      title: "What it covers today",
      regions: "21",
      regionsLabel: "body regions",
      structures: "114",
      structuresLabel: "muscles and tendons, each an estimate",
      activities: "80",
      activitiesLabel: "activities",
      weeks: "4",
      weeksLabel: "earlier weeks of your own to compare with",
    },
    /** The grey line beside the section title. */
    lede: "Five screens, with example data.",
    cta: "Get early access",
    /** The name and the one line under each picture. */
    bodyMap: { eyebrow: "Today", title: "The week's total and the regions carrying the most." },
    body3d: { eyebrow: "Body", title: "Each region as a level, against your own weeks." },
    decode: { eyebrow: "Review", title: `What ${APP_NAME} understood, before you save.` },
    voice: { eyebrow: "Voice or text", title: `Speak or type. ${APP_NAME} gets only the text.` },
    heatmap: { eyebrow: "Trends", title: "Body regions by day, for one week or four." },
    /** Text alternatives of the screenshots in the phones. */
    alts: {
      bodyMap: `${APP_NAME} app, Today screen: the week's estimated total in AU, a 3D figure coloured from low to high, and the four regions carrying the most`,
      body3d: `${APP_NAME} app, Body screen: a 3D figure coloured by body region on a low to high scale, the thighs highest, with the count of 21 regions`,
      decode: `${APP_NAME} app, Decode session screen: a typed sentence about tennis on clay and a run, understood as tennis, 140 minutes, session RPE 7, clay, every field editable`,
      voice: `${APP_NAME} app, listening screen: the spoken sentence in large type above a moving wave`,
      heatmap: `${APP_NAME} app, Trends screen: a grid of body regions by day of the week, each cell shaded from low to high`,
    },
  },
  product: {
    titleStart: "Everything you log, in one",
    titleAccent: "record.",
    /** Text alternatives of the screenshots in the cards, in the order of the cards. */
    alts: [
      `${APP_NAME} app, Decode session screen: a typed sentence about tennis and a run, understood as tennis with its date, duration, effort and surface, every field editable`,
      `${APP_NAME} app, Body screen: a 3D figure coloured by body region on a low to high scale, with the count of 21 regions`,
      `${APP_NAME} app, Trends screen: the week's estimated total in AU above a grid of body regions by day, each cell coloured from low to high`,
      `${APP_NAME} app, check-in on the Today screen: sleep quality, fatigue, stress and soreness, each rated from 1 to 7, and an optional note`,
      `${APP_NAME} app, a tennis session: its estimated load in AU and the body regions it loaded most, each as a share of your highest region`,
      `${APP_NAME} app, Ask ${APP_NAME} screen: a typed question about how this week compared with last week, and the switch that turns the feature on`,
      `${APP_NAME} app, Sharing screen: who you share with (nobody yet), a link to share with someone, and who viewed what`,
    ],
    /** One short line per card. */
    cards: [
      { title: "Plain-language logging", body: "Type or dictate a session. Correct anything before saving." },
      { title: "Body-region load", body: "A level for each of 21 body regions, against your own weeks." },
      { title: "Weekly trends", body: "Each finished week against your last week and your four-week average." },
      { title: "Check-ins and soreness", body: "Four daily ratings and a soreness log. Private unless you share them." },
      { title: "Tennis in depth", body: "Matches, tournaments, surfaces, serve counts and equipment." },
      { title: `Ask ${APP_NAME}`, body: "Ask about what you've logged. Off until you turn it on." },
      { title: "Coaches, physios and guardians", body: "Invite people and choose what each one sees." },
    ],
  },
  /** The sports wall: what can be logged, and what the region estimates cover today. */
  sports: {
    body: "Log any sport. Body-region estimates cover these today.",
    listLabel: "Sports",
  },
  simpleDetailed: {
    title: "Simple or detailed.",
    alts: {
      simple: `${APP_NAME} app, Today in the Simple view: the week's estimated total in AU, a 3D figure coloured by body region, and the four regions carrying the most`,
      detailed: `${APP_NAME} app, Today in the Detailed view: the week's estimated total with last week's total, day-by-day bars with the days logged, and the comparison with the 4-week average`,
    },
    simple: { title: "Simple", body: "The week at a glance." },
    detailed: { title: "Detailed", body: "Every comparison, and a 3D body of 114 muscles and tendons, each an estimate." },
    /** The quiet link under the two rows: what the muscle and tendon estimates rest on. */
    more: SCIENCE_LINK_LABEL,
  },
  trust: {
    heading: "Private by default.",
    body: "Nothing is visible to anyone until you share it. Sharing is always your choice.",
    cards: [
      { number: "01", title: "Who sees what", body: "Only you, until you invite someone. We never sell data." },
      { number: "02", title: "Share by category", body: "You choose what each person sees. You can stop sharing at any time." },
      { number: "03", title: "For parents and guardians", body: "For athletes aged 13 and over. If you're under 18, a parent or guardian approves each coach or physio." },
      { number: "04", title: "A record of every view", body: "You can read who viewed what." },
      { number: "05", title: "Export or delete", body: "Download everything you've logged, or delete your account." },
      { number: "06", title: "It's not a doctor", body: "Not a medical device. If something hurts, talk to a physio or doctor." },
    ],
  },
  /** Who it is for: one line on the left, scattered app screens on the right. */
  goodFit: {
    title: "Who it is for",
    body: "Athletes, coaches, physios, parents and guardians. Each with their own account.",
    tag: "Athletes, coaches, parents",
    cta: "Get early access",
  },
  /** The centred line on black where the reference quotes a client: what Zamor does not do. The detail is `/science#limits`. */
  quote: {
    lead: `${APP_NAME} describes the training you logged.`,
    muted: "It is not a measurement, a forecast, a training plan or medical advice.",
    source: APP_NAME,
    role: `What ${APP_NAME} does not do`,
  },
  /** The few questions a visitor really asks, each in one or two sentences. Method questions are a link to `/science`. */
  faq: {
    title: "Have questions?",
    items: [
      {
        question: "Which sports can I log?",
        answer: "Any sport. Body-region estimates cover 80 activities today, with tennis in the most depth.",
      },
      {
        question: "Do I need a watch or a sensor?",
        answer: "No. Every number starts from what you type or say.",
      },
      {
        question: "How are the numbers worked out?",
        answer: "Session load is minutes × your effort rating out of 10. Everything else is explained on one page.",
        link: { label: SCIENCE_LINK_LABEL, href: SCIENCE_PATH },
      },
      {
        question: "Who can see what I log?",
        answer: "Only you, unless you invite someone and choose what they see. You can stop sharing at any time.",
      },
      {
        question: "Is this medical advice?",
        answer: `No, ${APP_NAME} is a training record, not a medical device. If something hurts, talk to a physio or doctor.`,
      },
      {
        question: "What happens after I ask for early access?",
        answer: "We email you when the beta opens, and you create your own account. We delete your entry after 180 days.",
      },
    ] as readonly { question: string; answer: string; link?: { label: string; href: string } }[],
  },
  earlyAccess: {
    title: "Want to try it early?",
    body: "Leave your email and we'll tell you when the beta opens.",
    emailLabel: "Email",
    emailPlaceholder: "you@example.com",
    ageLabel: "I'm 13 or older",
    submit: "Join",
    /** What a person must know before leaving an email: who it is for, and what is stored for how long. */
    smallPrint: [
      "For athletes aged 13 and over. Coach, staff and parent accounts are for adults.",
      "We store your email, your age confirmation, when you signed up and which link you came from, nothing else. We delete it after 180 days.",
    ],
    /** Appended to the small print when `PRIVACY_CONTACT_EMAIL` is set: "To be removed sooner, email <address>." */
    removalNote: "To be removed sooner, email",
  },
  footer: {
    label: "Footer",
    columns: { product: "Product", legal: "Legal", about: "About" },
    backToTop: "Back to top",
    tagline: "Estimated training load, in one record for athletes and the people they choose to share it with. Not medical advice.",
    copyright: `© 2026 ${APP_NAME}.`,
    privacyPolicy: "Privacy notice",
    terms: "Terms of use",
    science: SCIENCE_LINK_LABEL,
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
  top: "top",
  does: "does",
  questions: "questions",
  howItWorks: "how-it-works",
  features: "features",
  product: "product",
  simpleDetailed: "simple-detailed",
  privacy: "privacy",
  earlyAccess: "early-access",
} as const;
