/**
 * Every user-facing string of the Science page (`/science`): how each number is worked out, what
 * it rests on and where it stops. Since 2026-12-03 this is the one place for method text (owner:
 * "take that off and add a page called something like scientific info and work"); the landing
 * page and the app link here and explain nothing themselves.
 *
 * Every claim is taken from docs/LOAD_MODEL.md (sections 1, 2, 4, 6.6, 6.7, 6.15, 6.16, 6.18, 12, 13 and 16), docs/SAFETY_AND_LANGUAGE.md (the pain log's rules),
 * docs/DESIGN.md (16.6, 16.8 to 16.13) and docs/research/ (the evidence brief and its follow-up
 * verification). Only references those research files cite are listed, each with how much of it
 * was read. Wording follows docs/SAFETY_AND_LANGUAGE.md: estimates, never a forecast, a
 * prescription or advice; the banned-wording scan runs on this file.
 */
import { APP_NAME } from "@/lib/brand";

export const SCIENCE_PATH = "/science";
/** The page's title. */
export const SCIENCE_TITLE = "Science";
/** The words of a link to the page, wherever a link needs words. */
export const SCIENCE_LINK_LABEL = `How ${APP_NAME} works`;

/** The section ids: other screens link to `/science#<id>`. Renaming one breaks those links. */
export const SCIENCE_ANCHORS = {
  sessionLoad: "session-load",
  bodyRegions: "body-regions",
  musclesTendons: "muscles-tendons",
  jointsTendonsBone: "joints-tendons-bone",
  painLog: "pain-log",
  levels: "levels",
  trends: "trends",
  limits: "limits",
  sources: "sources",
} as const;

export type ScienceAnchor = (typeof SCIENCE_ANCHORS)[keyof typeof SCIENCE_ANCHORS];

/** `/science`, or `/science#<section>`. */
export function scienceHref(anchor?: ScienceAnchor): string {
  return anchor ? `${SCIENCE_PATH}#${anchor}` : SCIENCE_PATH;
}

/** The five levels and where each starts, as a share of the athlete's own reference (`lib/load/levels.ts`). */
export const SCIENCE_LEVELS = [
  { key: "rest", name: "None", from: "0" },
  { key: "low", name: "Low", from: "above 0" },
  { key: "moderate", name: "Moderate", from: "from 25%" },
  { key: "high", name: "High", from: "from 50%" },
  { key: "very-high", name: "Very high", from: "from 75%" },
] as const;

type Fact = { value: string; label: string };

export type ScienceSection = {
  id: ScienceAnchor;
  number: string;
  title: string;
  /** What kind of thing this is, in a few words: published, Zamor's own estimate, or not validated. */
  status: string;
  /** The one line that answers the section. */
  lead: string;
  facts?: readonly Fact[];
  paragraphs: readonly string[];
};

export const SCIENCE_COPY = {
  meta: {
    description: `How ${APP_NAME} works out session load, body-region levels and trends, what is published, what is ${APP_NAME}'s own estimate, and what it does not do.`,
  },
  header: {
    label: "Site",
    home: `${APP_NAME}, home`,
    homeLink: "Home",
    login: "Log in",
    cta: "Get early access",
    /** For a signed-in visitor, in place of the two links above. */
    backToApp: "Back to the app",
  },
  hero: {
    eyebrow: SCIENCE_LINK_LABEL,
    title: SCIENCE_TITLE,
    summary: "How each number is worked out, what it rests on, and where it stops.",
    /** The page in three figures. */
    facts: [
      { value: "1", label: "published method: session load" },
      { value: "2", label: `estimates of ${APP_NAME}'s own: body regions, and the muscle groups on the body` },
      { value: "0", label: "measurements of your body" },
    ] as readonly Fact[],
  },
  toc: { label: "On this page" },
  example: {
    label: "Example",
    title: "Tennis practice",
    minutes: { value: "90", unit: "min" },
    effort: { value: "7", unit: "RPE" },
    load: { value: "630", unit: "AU" },
    /** The whole sum for assistive tech. */
    spoken: "Example: tennis practice, 90 minutes times an effort rating of 7 is an estimated 630 AU.",
  },
  levels: {
    label: "The five levels, as a share of your own highest region",
  },
  sections: [
    {
      id: SCIENCE_ANCHORS.sessionLoad,
      number: "01",
      title: "Session load",
      status: "Published method",
      lead: "Minutes × how hard it felt, out of 10.",
      paragraphs: [
        "After a session you give it one effort rating from 0 to 10. This is the session RPE (rating of perceived exertion). " +
          `${APP_NAME} multiplies it by the session's minutes. The result is the session load, in arbitrary units (AU). The weekly total is the week's session loads added up.`,
        "The method was published by Foster and colleagues in 2001. A 2017 review of 36 studies found it valid and reliable across sports, sexes, ages and levels, and weaker for intermittent, jump, speed and strength sessions.",
        "AU is not a physical quantity. It is an estimate for comparing your own sessions and weeks with each other, never with another athlete's.",
        "A session without a duration or an effort rating is saved, but adds nothing to the load until it has both.",
      ],
    },
    {
      id: SCIENCE_ANCHORS.bodyRegions,
      number: "02",
      title: "Body regions",
      status: `${APP_NAME}'s own estimate · not yet reviewed`,
      lead: "A second estimate, on its own scale, for 21 body regions.",
      facts: [
        { value: "21", label: "body regions" },
        { value: "80", label: "activities with weights: 9 sports, strength, conditioning and mobility" },
      ],
      paragraphs: [
        `Each activity ${APP_NAME} recognises has weights, set by hand, for the body regions it involves. The amount you did (minutes, sets and reps, or a count), scaled by its intensity and multiplied by those weights, gives each region's estimate.`,
        "This estimate has its own scale. It does not add up to your session load, and it is not a measurement. That is why a region is shown as a level, not as an AU figure.",
        "No sport scientist has reviewed the weights yet. Published studies informed which regions a movement involves, not the numbers.",
        "We found no validated method for estimating body-region load from a training log. A published review states that measures of tissue-specific load that can be used outside the laboratory are still lacking (Verheul and colleagues, 2020).",
        "An activity that is not recognised is saved and marked “Not recognised”. Its minutes and effort still count in the session load. It adds nothing to the region estimates.",
      ],
    },
    {
      id: SCIENCE_ANCHORS.musclesTendons,
      number: "03",
      title: "Muscle groups on the body",
      status: `${APP_NAME}'s own estimate · not yet reviewed`,
      lead: "The body is shaded by muscle group, from muscular work only.",
      facts: [
        { value: "1", label: "kind of estimate drawn on the body: muscular" },
        { value: "0", label: "numbers for a single muscle, tendon or ligament" },
      ],
      paragraphs: [
        "The body on Today and Body shows which muscle groups your logged activities involved. Only the muscular part of the region estimate is drawn. It is an estimate from weights set by hand, not a measurement.",
        "In the Detailed view every muscle of a group carries its group's shade. A single muscle has no number of its own. No validated method exists for splitting training load between the muscles of a group: muscle volume is not activity, and one share per muscle cannot follow technique, fatigue or the individual.",
        "Tendons, fascia and ligaments are named in the 3D model but never shaded. A training log cannot say how much a tendon, a joint or a bone carried, so the app shows counts for them instead.",
        "Where a published study gives an order, the weights follow it. In the acceleration phase of the tennis serve, pectoralis major and subscapularis were the most active shoulder muscles, ahead of serratus anterior and latissimus dorsi (Ryu and colleagues, 1988, as cited in Kovacs and Ellenbecker, 2011).",
        "Left and right are not split. When your playing hand and backhand are known, one sentence says in words which side your strokes are on. For athletes under 18 the Detailed view keeps the drawn figure and does not show the 3D muscle model.",
      ],
    },
    {
      id: SCIENCE_ANCHORS.jointsTendonsBone,
      number: "04",
      title: "Joints, tendons and bone",
      status: "Counts from your log · no estimate",
      lead: "Counts of what you logged, never a level or a colour.",
      paragraphs: [
        "Under the body, the Detailed view lists a few named sites, such as the shoulder and elbow of the racket arm, the wrist and the front of the knee. Each site shows plain counts from your log: serves, court minutes, running distance you entered, hard strength sets.",
        "Each count says where it comes from: stated by you, taken from your log, or estimated. Match serves worked out from the sets played are marked as estimated. Last week's count sits beside this week's.",
        "A count has no level, no shade and no limit. It is not an estimate of what a tendon, a joint or a bone carried, and it is never compared with other athletes.",
        "Strength work is shown the same way: sets, reps, the heaviest weight and the volume load (sets × reps × kg) per lift, as you logged them. Volume load is in kilograms and is not part of the load in AU.",
      ],
    },
    {
      id: SCIENCE_ANCHORS.painLog,
      number: "05",
      title: "Pain log and check-in",
      status: "Your own record · fixed rules",
      lead: "Your own entries, and fixed rules for one fixed sentence.",
      paragraphs: [
        "You log soreness or pain for one of 18 body areas, with a side, a number from 0 (none) to 10 (worst imaginable), whether it changed your training, and any of six things you noticed. The log records what you felt. It never asks for or names a cause, and it is never drawn on the muscle estimate.",
        `One sentence can appear for an area: that it may be worth having checked by a qualified professional, such as a physio or doctor, and that ${APP_NAME} can't tell you what is causing it. The wording is fixed. The reasons shown under it repeat what you logged.`,
        "The sentence is shown when, for that area and side, any of these is true: you could not train once, or reduced training twice, in the last 14 days; you ticked one of the six things in the last 14 days; you logged pain on 3 or more days this week; you logged pain at least 3 times over more than 3 weeks; or you rated pain 7 or more this week. Soreness on its own never shows it.",
        "Choosing the head area always shows a short note about head knocks, whatever you enter. A second note, about symptoms during exertion, can be opened from the same sheet.",
        "The daily check-in compares each answer with your own last 28 days, once 14 of them are logged: above, about or below your usual. Hours slept are shown as your 7-day and 28-day averages. Neither is compared with other athletes, and neither changes any load number.",
        "Illness notes, health problems and measurements are your own record too. They are shown as you entered them, and only you see them.",
      ],
    },
    {
      id: SCIENCE_ANCHORS.levels,
      number: "06",
      title: "Levels",
      status: "Compared with you only",
      lead: "From None to Very high, against your own highest region.",
      paragraphs: [
        "A region's level is its estimate as a share of your highest region in the shown week or in the logged weeks among the four before it. Until you have a full week logged, your regions are compared with each other.",
        "Very high means about as much as any region of yours carried in a recent week. It is not a limit, a target or a threshold, and it is never compared with other athletes.",
        "None means no estimate for that region. It is not the same as a rest day: a day that was not logged, or an activity that was not recognised, also gives none.",
        "In the app the five levels run from green for None, through yellow and orange, to red for Very high. Red means the most of your own load in the period, nothing else; it is not a warning. The level word, or in the heat map its short code (N, L, M, H, VH) explained in the key below the grid, is always shown with the colour.",
      ],
    },
    {
      id: SCIENCE_ANCHORS.trends,
      number: "07",
      title: "Trends",
      status: "A description, not a forecast",
      lead: "This week against last week and your four-week average.",
      paragraphs: [
        "A finished week's total is compared with the week before, and with the average of the four weeks before it. Only weeks you logged go into that average, so a gap in logging does not look like a rise. A week still in progress is not compared with full weeks.",
        "Two rolling daily averages sit beside the totals: a 7-day and a 28-day weighted average, in which recent days count more. The first follows your recent days, the second your usual. Until you have 42 days of data (six weeks) they are marked “Still settling”. Days you logged and days you marked as rest count towards the 42; a day that was not logged is skipped.",
        `${APP_NAME} shows the two averages side by side and does not divide one by the other. The acute:chronic workload ratio is disputed in the published literature, and ${APP_NAME} does not use it.`,
        "A day you did not log is shown as “Not logged”, not as a rest day. A rest day is one you mark yourself. Both add 0 AU to the weekly total. The rolling averages skip a day that was not logged and count a rest day as zero.",
        "The Detailed view also counts the week by session type (court, match, gym, conditioning), the hard days (a session rated 7 or more) and the rest days you marked. These are counts, with no target.",
      ],
    },
    {
      id: SCIENCE_ANCHORS.limits,
      number: "08",
      title: "Limits",
      status: `What ${APP_NAME} does not do`,
      lead: `${APP_NAME} describes the training you logged. Nothing more.`,
      paragraphs: [
        "No measurement of your body. Every load number starts from what you type or say.",
        "No forecast. It does not say how your body will respond to training.",
        "No training prescription. It does not tell you how much to train, and it sets no targets or limits.",
        `No medical advice. ${APP_NAME} is a training record, not a medical device, and it names no condition.`,
        "If something hurts, talk to a physio or doctor.",
      ],
    },
  ] as readonly ScienceSection[],
  sources: {
    id: SCIENCE_ANCHORS.sources,
    number: "09",
    title: "Sources",
    status: "Published references",
    lead: `What is published, and what is ${APP_NAME}'s own.`,
    intro: "Each reference says what it is used for and how much of it we read.",
    usedFor: "Used for",
    read: { full: "Full text read", abstract: "Abstract only" },
    references: [
      {
        citation:
          "Foster C, Florhaug JA, Franklin J, Gottschall L, Hrovatin LA, Parker S, Doleshal P, Dodge C. 2001. A new approach to monitoring exercise training. J Strength Cond Res 15(1):109-115.",
        use: "The session load formula: duration × session RPE.",
        read: "full",
      },
      {
        citation:
          "Haddad M, Stylianides G, Djaoui L, Dellal A, Chamari K. 2017. Session-RPE method for training load monitoring: validity, ecological usefulness, and influencing factors. Front Neurosci 11:612.",
        use: "How well session load holds up: valid and reliable across sports in 36 studies, weaker for intermittent, jump, speed and strength sessions.",
        read: "full",
      },
      {
        citation:
          "Arney BE, et al. 2019. Comparison of RPE (rating of perceived exertion) scales for session RPE. Int J Sports Physiol Perform 14(7).",
        use: "Different rating scales give different absolute numbers, so one 0 to 10 scale is used and AU is compared only within one athlete.",
        read: "abstract",
      },
      {
        citation:
          "Williams S, West S, Cross MJ, Stokes KA. 2017. Better way to determine the acute:chronic workload ratio? Br J Sports Med 51(3):209-210.",
        use: `The weighted-average formula behind the 7-day and 28-day averages. ${APP_NAME} uses the averages, not the ratio.`,
        read: "full",
      },
      {
        citation:
          "Impellizzeri FM, Tenan MS, Kempton T, Novak A, Coutts AJ. 2020. Acute:chronic workload ratio: conceptual issues and fundamental pitfalls. Int J Sports Physiol Perform 15(6):907-913.",
        use: `One of the published critiques of the ratio, and why ${APP_NAME} shows none.`,
        read: "abstract",
      },
      {
        citation:
          "Moussa I, Leroy A, Sauliere G, Schipman J, Toussaint JF, Sedeaud A. 2019. Robust Exponential Decreasing Index (REDI): adaptive and robust method for computing cumulated workload. BMJ Open Sport Exerc Med 5(1):e000573.",
        use: "Weighted averages need a start-up period and are sensitive to missing days: the reason for “Still settling” and “Not logged”.",
        read: "full",
      },
      {
        citation:
          "Verheul J, Nedergaard NJ, Vanrenterghem J, Robinson MA. 2020. Measuring biomechanical loads in team sports: from lab to field. Sci Med Football. doi:10.1080/24733938.2019.1709654.",
        use: "Tissue-specific load cannot yet be measured outside the laboratory: the reason the body-region and muscle numbers are called estimates.",
        read: "full",
      },
      {
        citation:
          "Kovacs M, Ellenbecker T. 2011. An 8-stage model for evaluating the tennis serve. Sports Health 3(6):504-513.",
        use: "The order of shoulder muscle activity in the serve's acceleration phase, which it cites from Ryu and colleagues (Am J Sports Med 1988;16:481). The 1988 paper itself was not read.",
        read: "full",
      },
    ] as readonly { citation: string; use: string; read: "full" | "abstract" }[],
    own: {
      title: `${APP_NAME}'s own, not validated`,
      items: [
        "The weights that link each activity to body regions.",
        "Which muscle group each muscle of the 3D body is shaded with.",
        "The level steps at 25%, 50% and 75% of your own highest region.",
      ],
    },
    model: {
      title: "The 3D body",
      /** The attribution BodyParts3D requires wherever the model is shown (`public/models/LICENSE.txt`), verbatim. */
      attribution: "BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International",
      licenceUrl: "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html",
      licenceLabel: "BodyParts3D licence",
      body: `The muscles, tendons and skeleton of the Detailed body are built from BodyParts3D 4.0. Changes made: meshes simplified, merged and relabelled as 114 structures; coordinates converted. Five structures absent from BodyParts3D 4.0 (latissimus dorsi, rectus abdominis, patellar tendon, quadriceps tendon, plantar fascia) were drawn by ${APP_NAME} from landmarks of the same model.`,
      figure: "The body figure of the Simple view is built from the MakeHuman base mesh, released under Creative Commons CC0 1.0.",
    },
  },
} as const;
