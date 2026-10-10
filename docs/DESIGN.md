# Zamor UI design (app screens and landing page)

Source: the "Zamor Launch Campaign" design (October 2026). This document is the written form of
that design, adjusted where it conflicted with `docs/SAFETY_AND_LANGUAGE.md` or showed features
from later roadmap phases. Where this document and the design differ, this document wins.

Brand: the product is called **Zamor** in the UI and in marketing. The codebase, package names,
cookie name and environment variables keep the `athleteos` name.

## 1. Principles that override the design

1. Every load number shows the word **Estimated**, the unit **AU** and a confidence indicator
   (`LoadStat` / `ConfidenceBadge`), including the big region number and every row of the region
   list. The design's bare "92" is not allowed.
2. Numbers stay in AU. The design's 0–100 "score" is not adopted: a normalised index would be a
   load-model change needing `docs/LOAD_MODEL.md`, an engine bump and sport-scientist review. Bars
   are relative to the largest region in the shown period.
3. Comparisons are **vs last week** (Phase 2 data). "vs your average" / "vs your 4-week average"
   arrives with Phase 3 baselines. Deltas are typeset in the neutral text colour, never red,
   orange or green. Wording: "+38% vs last week", "about the same as last week", "−6% vs last
   week" (the existing descriptor helpers round to 5% and say "about the same" under 5%).
4. The load-level words **Low / Moderate / High / Very high** describe a region **relative to the
   athlete's other regions in the shown period**: very high ≥ 75% of the largest region's total,
   high ≥ 50%, moderate ≥ 25%, low > 0, rest = 0. The legend says so ("relative to your other
   regions this week"). Levels are never colour-only: the word or the number is always printed.
5. No AI-written tips or advice anywhere ("Worth planning a lighter serving day…" is out). The
   "Why is this high?" answer is the deterministic breakdown (contributors, load types, sessions)
   and the existing "How was this calculated?" panel.
6. No **Coach** tab (Phase 6). No sharing, export or "remembers next time" claims (Phases 3, 5, 6).
7. No alarm framing: no red meters, no "danger", no "risk", no "injury", no wording that names a
   condition.
   The e2e helpers `expectNoAlarmWording` / `checkLoadScreen` keep enforcing this.
8. Everything works at 375px wide with 16px gutters, 44px tap targets, keyboard access and
   labelled values (AC2.4, AC2.5 stay green).

## 2. Design tokens

Light theme (the design). Keep a dark theme with the same roles; the existing token structure in
`frontend/src/app/globals.css` stays (CSS variables on `:root`, dark override, `@theme inline`).

| Token | Light | Role |
|---|---|---|
| `--background` | `#F4F6FB` | page background |
| `--surface` | `#FFFFFF` | cards, nav, inputs |
| `--surface-muted` | `#E9EDF5` | toggle track, empty bars, rest cells |
| `--border` | `#DDE3EF` | hairlines |
| `--foreground` | `#0E1A4B` | text (deep navy) |
| `--muted` | `#5B6480` | secondary text |
| `--primary` | `#2B5CF6` | buttons, active nav, links, "high" |
| `--primary-strong` | `#1E45C8` | pressed / hover |
| `--primary-foreground` | `#FFFFFF` | text on primary |
| `--primary-soft` | `#E4EBFF` | tinted chips and info boxes |
| `--accent` | `#CBFF3A` | lime pill ("High · above last week"), assumption banner tint `#F3FFCC` |
| `--accent-foreground` | `#0E1A4B` | text on lime |
| `--load-rest` | `#E9EDF5` | 0 / rest |
| `--load-low` | `#D9E2FB` | low |
| `--load-moderate` | `#93A9F2` | moderate |
| `--load-high` | `#2B5CF6` | high |
| `--load-very-high` | `#0E2A8F` | very high |
| `--error` / `--error-soft` | `#B42318` / `#FDECEA` | form errors only (never for load) |
| `--focus` | `#2B5CF6` | focus ring |

Landing page only (dark): background `#0B1026`, panel `#121A3D`, blue panel `#2B5CF6`, lime
`#D4FF3F`, text `#FFFFFF`, muted `#AEB6D6`.

Type: system sans stack (no webfont download at build time). Display headings are **heavy italic**
(`font-black italic tracking-tight`, 28px on screens, 44–72px on the landing page). Section
titles 18px/700. Body 15px. Numbers use `tabular-nums`. Radii: cards 20px, buttons 14px, chips
10px, pills 999px. Cards have no border and a very soft shadow (`0 1px 2px rgba(14,26,75,.06)`).

## 3. App shell

- Header (unchanged structure, restyled): wordmark **Zamor** on the left, athlete name and
  "Log out" on the right. Page titles are each page's `<h1>`.
- Bottom nav: a floating white pill 16px from the edges and above the safe area, five slots:
  **Today** (house), **Body** (figure), **+** (56px primary circle, raised, label "Log a session",
  goes to `/today#log` and focuses the composer), **Trends** (line chart), **History** (clock).
  Active item: primary colour + bold. Body and Trends keep `?start=` between them as Week/Body
  did.
- Routes: `/today`, `/body`, `/body?region=<id>` (region detail, see §5), `/trends` (replaces
  `/week`; `/week` redirects to `/trends` keeping the query), `/history`, `/sessions/[id]`,
  `/login`, `/signup`, `/` (landing page, public; with the auth cookie it redirects to `/today`).
- Simple / Detailed segmented toggle (one component, used on Today, Body and Trends): a rounded
  track with a white sliding thumb, 44px tall, `role="tablist"`. Remembered per screen in
  `localStorage` (wrapped in try/catch).

## 4. Today (`/today`) — design page 1

Header line: the date ("Thursday, Oct 9", device locale). Title: **Your body this week**.

Simple:
- Card "Overall load": a lime pill with the week's comparison, e.g. "Above last week · +12%",
  "About the same as last week", "Below last week · −8%". Below it the `LoadStat` for the week's
  total ("Estimated 3,120 AU", confidence, source) and the completeness indicator.
- Body map, front and back, coloured by level (§1.4), each region labelled with its value on the
  shape as today (AC2.5). Legend: Low / Moderate / High / Very high, "relative to your other
  regions this week".
- Three stat cards in a row: **Most loaded** (region, filled primary-strong), **Next highest**
  (second region, showing its own level word), **Least loaded** (lowest non-zero region, or
  "Rest" if all zero). Never "Freshest": load exposure says nothing about recovery. Each card is
  a link to the region detail.
- The composer: "What did you do today?" with the mic button (existing `LogComposer`), then
  recent sessions (existing `RecentSessions`).

Detailed: the same plus the full region list of §5 under the map.

Data: the current week's `WeeklySummary` (and the previous week's for the comparison, which the
existing hooks already fetch for `change_vs_previous_week_pct`).

## 5. Body (`/body`) — design page 2, and region detail — design page 3

Title **Body load**, right-aligned "Last 7 days" (the shown week's range when a past week is
selected; the week selector stays).

- Load-type filter chips (horizontal scroll, 44px tall): All, Muscular, Joint, Tendon, Rotational,
  Deceleration, Impact, Neuromuscular, Metabolic, Repetition (labels from `LOAD_TYPE_LABELS`).
  A chip filters the map and the list to `by_load_type[type]`.
- Body map as on Today.
- "All 16 regions" list (plus the Whole body stat as a separate row), sorted by total: name, bar
  (relative to the largest), value as `LoadStat` compact ("Estimated 1,240 AU" with confidence
  dots), delta "+40% vs last week" in neutral text. Rows are 56px tall, whole row tappable.
- Unmapped activities list (AC2.6) and stale notice stay below the list.

Region detail (`/body?region=<id>`, opened by tapping a shape, a stat card or a row; a sheet on
small screens is acceptable, a full screen is preferred):
- Back button, "Detailed · <week range>".
- Title: region name. Level pill (§1.4). Big number as `LoadStat` ("Estimated 1,240 AU", confidence,
  source). Delta "vs last week".
- Card "Last 28 days": one bar per day, the shown week's bars in primary, earlier weeks lighter,
  a dashed line at the 28-day mean, labelled "daily estimate (AU)". Data: four weekly summaries
  (`RegionSummary.by_day`, engine ≥ 0.2.3). While loading show skeleton bars; if a week fails,
  show the bars that loaded and a one-line notice.
- Card "Type of load": horizontal bars per load type from `by_load_type`, value printed.
- Card "What built it": stacked bar + legend from `top_contributors` (name, pct), then the list of
  sessions behind it (from the week's `sessions` that contain the activity, when available).
- "How was this calculated?" (existing `ExplainPanel`). No AI tip.

## 6. Trends (`/trends`) — design page 5

Title **Trends**, right-aligned week range. Segments: **Week** and **4 weeks** (no "Season").

- Week: heatmap, rows = the 16 regions (sorted by weekly total), columns = Mon–Sun, cell colour =
  level of that day's region value relative to the largest cell in the grid (§1.4), each cell has
  an accessible name "Shoulder, Tuesday, estimated 310 AU" and shows the value on hover/focus.
  Legend: Rest / Low / Mod / High / V. high. Data: `RegionSummary.by_day`.
- 4 weeks: same grid, columns = the four weeks ending with the shown one.
- Card "Biggest changes vs last week": up to three regions with the largest absolute % change,
  value in neutral text with "+" or "−".
- Detailed (below the heatmap): the former Week screen content — total `LoadStat`, day strip,
  sport mix, sessions list with source badges, monotony/strain stats, completeness, explain panel.

## 7. Decode session — design page 4 (the parse review)

This is the existing `SessionReview`, restyled. Title **Decode session**.

- The athlete's text in a primary-coloured speech bubble.
- Breadcrumb "Activity → Movements → Body parts → Load" (decorative, `aria-hidden`; the real
  structure is the cards).
- One card per activity: name (bold) and the quantities on the right ("120 min · RPE 8 · ~80
  serves" / "4 × 5 · 100 kg"). Movement chips (grey) from the knowledge base entry's
  `movement_patterns`; body-part chips in two tiers by the entry's max region weight across load
  types: **primary** (≥ 0.7, strong tint) and **secondary** (below, soft tint), tier in the chip
  title and screen-reader text. The level words (Low … Very high) are reserved for estimates and
  are not used for knowledge-base weights. A note under the chips: "Body parts come from the
  knowledge-base entry; the load estimate is computed after you save." Chips come from
  `GET /kb/activities` (fields `movement_patterns`, `regions`, `whole_body` omitted); an unmapped
  activity shows "Not recognised yet" and the existing picker. Inline editing of every field
  stays (expand on tap).
- Assumptions in a lime-tinted banner: "I assumed full-court play for the rest of tennis. Tap to
  change." Each assumption is a button that expands the related field.
- The clarification question stays as tappable options.
- Primary button **Add to my body load** (= save). The load is computed after saving; the session
  detail then shows the session load card.

## 8. Landing page (`/`) — design page 8

Public, dark theme, single page, mobile first. Sections in order:

1. Nav: **ZAMOR.** wordmark, links Features / Simple & detailed / Privacy, button **Get early
   access** (anchor to the form).
2. Hero: eyebrow "Early access · tennis first"; H1 "KNOW WHAT TRAINING DOES TO YOUR BODY." with the
   last two lines in lime; paragraph "Tell Zamor about your session the way you'd tell a teammate.
   It works out which body regions did the work and keeps a running estimate, so you can see when
   one area is carrying more than usual."; buttons **Get early access** (lime) and **How it
   works**. Visual: the body map (real `BodyMap` component with the example week) with two
   floating cards: "Shoulder · Estimated 1,240 AU · Very high · +40% vs last week" and "AI DECODED
   · '~80 serves, hard' · Shoulder, Trunk and obliques, Calves". Caption "Example week".
3. Lime marquee strip: TENNIS / STRENGTH / RUNNING / MOBILITY / MORE SPORTS LATER.
4. "WHAT IT ACTUALLY DOES." + "No menus to fill in, no guessing which muscles a drill hits. Here's
   what Zamor does with what you tell it." Cards:
   - AI DECODE — "JUST DESCRIBE YOUR SESSION." — "'Two hours of tennis, ~80 serves, then
     deadlifts.' That's enough. Zamor splits it into movements and body parts, and tells you what
     it assumed so you can correct it." Visual: the Decode card (static markup with the example
     session; movement and body-part chips).
   - TRACKED — **16** body regions, front & back — **9** types of load per region.
   - WEEKLY HEATMAP — "SEE WHERE THE WEEK LANDED." Visual: the heatmap with the example week.
   - EVERY REGION — "EVERY REGION, SIDE BY SIDE." Visual: the region list.
   - DRILL IN — "TAP A REGION TO SEE WHY IT'S HIGH." Visual: the region detail (no AI tip).
5. "SIMPLE OR DETAILED." Simple: "For most days: one body map and what's carrying the most load."
   Detailed: "For when you want to dig in: every region, every day, compared with last week."
6. Three trust cards:
   - 01 **It shows its guesses** — "If Zamor isn't sure what a drill was, it says so. You can fix
     anything in a tap."
   - 02 **Your data is yours** — "Private by default. Nobody else sees your training, and we never
     sell data."
   - 03 **It's not a doctor** — "Load estimates help you plan training. They are not medical
     advice. If something hurts, talk to a physio or doctor."
7. "WANT TO TRY IT EARLY?" — "We're starting with tennis players. Leave your email and we'll tell
   you when the beta opens. No spam." Form: email, checkbox **I'm 13 or older** (required), button
   **Join**. Success: "You're on the list. We'll email you when the beta opens." Errors inline.
   Small print: "Works on iPhone and Android in the browser · Beta date to be announced · We store
   your email, your age confirmation, when you signed up and which link you came from, nothing
   else. We'll delete it once the beta opens." When `PRIVACY_CONTACT_EMAIL` is set (product owner, before launch): "To be
   removed sooner, email <address>." The form sends `source: "instagram"` when the page was
   opened with `?src=instagram`, else `"landing"` (the backend allowlist); nothing else is sent.
   Pre-launch checklist (counsel and product owner): privacy notice, contact address, whether
   the age gate should be a neutral age question rather than a leading checkbox, and whether to
   confirm address ownership (double opt-in) before any beta email goes out; today anyone can
   submit a third party's address and the API answers 202.
8. Footer: ZAMOR. · Features · Privacy (anchor to the trust cards) · © 2026 Zamor.

All phone visuals are the real components rendered with a deterministic **example week** dataset
(`frontend/src/lib/demo/`), labelled "Example week", never a real athlete's data.

## 9. Example week dataset (used by the landing page and Storybook-style previews)

Region totals (AU) and vs-last-week deltas, 16 knowledge-base regions:

| region_id | total | vs last week |
|---|---|---|
| shoulder | 1240 | +38% |
| forearm_wrist | 990 | +12% |
| quadriceps | 960 | +5% |
| calves | 950 | +9% |
| trunk_obliques | 930 | +15% |
| hip_adductors | 880 | +22% |
| hip_glutes | 860 | +3% |
| hamstrings | 650 | −4% |
| achilles | 640 | +6% |
| lumbar | 640 | +2% |
| hip_flexors | 610 | 0% |
| upper_back | 600 | +7% |
| chest | 590 | +10% |
| knee | 560 | +4% |
| ankle_foot | 510 | +1% |
| elbow | 300 | −6% |

Deltas are computed from a `previousWeek` dataset and rendered with the app's shared
"vs last week" formatter, which rounds to the nearest 5% (so the shoulder reads "+40% vs last
week" on the page); the table's percentages are the raw inputs. Region names are the
knowledge-base names ("Shoulder", not "SHOULDERS"). The landing page formats numbers in fixed
English because it is static marketing copy; the app follows the device locale.

Shoulder contributors: Serve practice 52%, Overhead press 21%, Point play 14%, Shoulder band
routine 13%. Shoulder by load type: repetition, rotational, joint, tendon, muscular in that order.
Confidence 0.7, source `reported`.

## 10. As built (2026-10-10): deviations from the sections above

- Current-week title aside reads "This week" (the week is Monday to Sunday, not a trailing seven
  days); past weeks show the date range.
- Body: Simple shows the three stat cards, Detailed the 16-row region list; the unmapped list
  and stale notice appear in both.
- "What built it" lists contributors only. The sessions behind a contributor are not derivable
  from `WeeklySummary.sessions[]` (no activity ids); adding them is a backend follow-up.
- Heatmap cells always print their value (not only on hover or focus); the scroller is a named,
  focusable region with the region column sticky.
- The 28-day mean line is the average of the days that loaded, labelled as such, so a failed week
  never silently shifts it; failed weeks render as "not available" with a retry.
- The 4-weeks Trends grid uses weeks as columns (labelled by their Monday).
- "vs last week" needs the previous week's summary: one extra `GET /load/weekly` per load screen
  (`usePreviousWeek`), and the region detail and 4-weeks grid fetch two more (`useRegionHistory`).
  Moving this server-side is a possible optimisation.
- Base text keeps the existing Tailwind sizes (inputs stay 16px to avoid iOS zoom).
- The body silhouette is still the simplified Phase 2 geometry; redrawing it closer to the design
  is a follow-up that must keep AC2.5 (numbers on every shape, accessible names with "AU").
- Trends has no "Season" segment; Decode chips use primary/secondary tiers (§7); stat cards are
  "Most loaded / Next highest / Least loaded" (§4).
