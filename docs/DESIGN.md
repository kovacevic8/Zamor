# Zamor UI design (app screens and landing page)

Source: the "Zamor Launch Campaign" design (October 2026). This document is the written form of
that design, adjusted where it conflicted with `docs/SAFETY_AND_LANGUAGE.md` or showed features
from later roadmap phases. Where this document and the design differ, this document wins.

Brand: the product is called **Zamor** in the UI and in marketing. The codebase, package names,
cookie name and environment variables keep the `athleteos` name.

## 1. Principles that override the design

1. Every load number shows its value with the unit **AU**, a confidence indicator and a small
   **info control** (`LoadInfo`, an "i" button) that opens how the number was worked out, its
   confidence and its source, and says it is an estimate in arbitrary units, not a medical
   measurement. The design's bare "92" is not allowed. **Changed in Phase 7b (owner
   2026-10-28, ROADMAP 7b item 8, AC7b.13):** load numbers in the app no longer carry the word
   "Estimated" (it used to prefix every label: "Estimated weekly total"). CLAUDE.md rule 3 is
   still met: confidence and source stay on screen next to the number (`ConfidenceBadge` /
   `ConfidenceDots`, `SourceBadge`) and are always one tap or one Enter away in the info panel;
   the API keeps every field. Rules for the control:
   - It is a real `<button>` (44px target, visible focus) named "About <name>: how it is worked
     out, confidence and source", with `aria-expanded` / `aria-controls`; Enter or Space opens
     the panel right after it, Escape closes it and returns focus. The panel lists "How it's
     worked out" (fixed method text, `src/lib/load/method.ts`), "Confidence" and "Source".
   - A standalone number (`LoadStat`: weekly total, session load, region total, whole body,
     monotony, strain, rolling averages, planned / logged) has its own control. A row inside a
     link or button (region list, biggest changes) gets a sibling control beside the row, never
     nested. A chart or grid whose cells are all the same kind of value (heatmap, day strip,
     body map, 28-day history, stat cards, sessions list, by sport, session regions) has one
     control at its heading, and each cell keeps its own number and accessible name.
   - Markup contract for tests: a load number carries `data-load-number`, its group
     `data-load-info-scope`, the control `data-load-info` (`e2e/quiet-estimates.spec.ts`).
   - API-written prose (the narrative, digest observations, Ask Zamor answers) is shown as the
     API sends it and may still say "estimated"; it is text, not a load number. The source
     label `ai_estimated` reads "Filled in by AI".
   - The public website follows the owner's rule that it never says "estimate"; its demo
     components share `LoadStat` / `BodyMap` and so dropped the word too.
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
6. No **Coach** tab (Phase 6). Sharing and export shipped in Phases 5 and 6, so the public site
   may describe them in approved wording only: sharing is by category, the athlete chooses it,
   can stop it at any time and is never required to share (under 18s: a parent or guardian
   approves each coach or physio); export is JSON or CSV files plus a PDF summary. AI tips, "remembers next
   time" claims and video stay out. Owner decision 2026-10-28: Zamor connects to no devices, so
   the public site names no imports, wearables, Apple Health, WHOOP, Garmin or Health Connect.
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

Public website only (landing, log in / sign up and the email-link screens, privacy notice and
terms): the light marketing look described in section 8 (cream `#F4F1EC`, ink `#0F1F1A`, peach
and mint accents, Geist), scoped by `[data-theme="site"]` in `frontend/src/app/site.css`. The
app screens below keep these tokens and the system font.

Type (app screens): system sans stack (no webfont download at build time). Display headings are **heavy italic**
(`font-black italic tracking-tight`, 28px on screens). Section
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
  `localStorage` (wrapped in try/catch). Since 2026-12-04 it is the first control under the page title on all
  three screens, above the week selector and the body (section 16.18).

## 4. Today (`/today`) — design page 1

Header line: the date ("Thursday, Oct 9", device locale). Title: **Your body this week**.

Simple:
- Card "Overall load": a lime pill with the week's comparison, e.g. "Above last week · +12%",
  "About the same as last week", "Below last week · −8%". Below it the `LoadStat` for the week's
  total ("Estimated 3,120 AU", confidence, source) and the completeness indicator.
- Body map, front and back, coloured by level (§1.4), each region labelled with its value on the
  shape as today (AC2.5). Legend: Low / Moderate / High / Very high, "relative to your other
  regions this week".
- *(Removed 2026-12-02, section 16.8: the three stat cards.)* Three stat cards in a row: **Most loaded** (region, filled primary-strong), **Next highest**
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
- "All 21 regions" list (16 until KB 0.5.0; the count is whatever the knowledge base has) (the Whole body stat as a separate row was removed 2026-12-04, medical-biomechanics review 2.2), sorted by total: name, bar
  (relative to the largest), value as `LoadStat` compact ("Estimated 1,240 AU" with confidence
  dots), delta "+40% vs last week" in neutral text. Rows are 56px tall, whole row tappable.
- Unmapped activities list (AC2.6) and stale notice stay below the list.

Region detail (`/body?region=<id>`, opened by tapping a shape, a stat card or a row; a sheet on
small screens is acceptable, a full screen is preferred):
- Back button, "Detailed · <week range>".
- Title: region name. Level pill (§1.4). Big number as `LoadStat` ("Estimated 1,240 AU", confidence,
  source). Delta "vs last week".
- *(Removed 2026-12-04 (medical-biomechanics review 4.2): the 28-day region chart.)* Card "Last 28 days": one bar per day, the shown week's bars in primary, earlier weeks lighter,
  a dashed line at the 28-day mean, labelled "daily estimate (AU)". Data: four weekly summaries
  (`RegionSummary.by_day`, engine ≥ 0.2.3). While loading show skeleton bars; if a week fails,
  show the bars that loaded and a one-line notice.
- *(Removed 2026-12-04 (medical-biomechanics review 4.2).)* Card "Type of load": horizontal bars per load type from `by_load_type`, value printed.
- Card "What built it": stacked bar + legend from `top_contributors` (name, pct), then the list of
  sessions behind it (from the week's `sessions` that contain the activity, when available).
- "How was this calculated?" (existing `ExplainPanel`). No AI tip.

## 6. Trends (`/trends`) — design page 5

Title **Trends**, right-aligned week range. Segments: **Week** and **4 weeks** (no "Season").

- Week: heatmap, rows = the 21 regions (16 until KB 0.5.0; sorted by weekly total), columns = Mon–Sun, cell colour =
  level of that day's region value relative to the largest cell in the grid (§1.4), each cell has
  an accessible name "Shoulder, Tuesday, estimated 310 AU" and shows the value on hover/focus.
  Legend: Rest / Low / Mod / High / V. high. Data: `RegionSummary.by_day`.
- 4 weeks: same grid, columns = the four weeks ending with the shown one.
- *(Removed 2026-12-04 (medical-biomechanics review 4.2).)* Card "Biggest changes vs last week": up to three regions with the largest absolute % change,
  value in neutral text with "+" or "−".
- *(Changed 2026-12-04 (review 4.2): no number in a heat-map cell; each cell prints a short level
  code instead, section 16.19.)*
- Detailed (below the heatmap): the former Week screen content — total `LoadStat`, day strip,
  sport mix, sessions list with source badges, completeness, explain panel (monotony and strain
  were removed from the screen on 2026-12-02, section 16.8).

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

## 8. Public website: landing page (`/`), auth and legal pages

> **2026-12-01, owner request: the landing page is built from a design handoff.** The owner
> chose a reference site (plugandplaydesign.co.uk), had the page designed against it, and handed
> over `design/zamor-handoff/` (`landing.html`, `zamor-site.css`, `DESIGN-NOTES.md`). Where this
> note and the older text below disagree (cream, peach, the photo hero, the interactive body map,
> the hero example card, the ticker, the product rail), this note and the handoff win.
>
> - **Look:** page `#FAFAFA`, ink and black bands `#080808`, greys `#808080` (large text),
>   `#6B6B6B` (small text on white), `#B2B2B2` (text on black), `#E5E5E5` (rules, light pill);
>   Geist 400 at -0.02em (500 names, 300 centred statement, 600 open tab); pictures 8px corners,
>   tags 2px, pills fully round and 40px tall; gutter 48px (16px phone), sections 120px (72px).
> - **Code:** `frontend/src/app/landing.css` is the handoff stylesheet with every rule scoped
>   under `.z` (the page wrapper) so its short class names cannot reach the app; the phone layout
>   is its container query at 720px. `frontend/src/components/landing/sections.tsx` holds one
>   component per section (19, numbered as in the handoff); `Top`, `LandingMotion`,
>   `SimpleDetailedTabs`, `FaqList` and `EarlyAccessForm` are the client parts. All strings are
>   in `copy.ts`. Not done: the handoff asked for the tokens to move into the Tailwind theme;
>   they stay in the scoped stylesheet so the page matches the mock exactly.
> - **Only layout and type come from the reference.** No client logos, testimonials from people,
>   awards or results figures: those slots hold the sports, product principles signed by Zamor,
>   what is tracked, and example figures labelled "Example"/"Est." with AU.
> - **Pictures:** `public/img/site/NN-*.jpg` come from the handoff and none is a photograph yet.
>   The step pictures 03 (Describe), 05 (Estimate) and 06 (Compare) and the card pictures 13 to
>   16, 18 and 19 are illustrations drawn by `frontend/scripts/make-site-pictures.py` into `public/img/site/art/` (owner
>   requests of 2026-12-04; 05 replaced the ribbons), each with a text alternative in `copy.ts`.
>   Later the same day the seven feature cards changed to real app screenshots in the phone frame
>   on a dark ground (`review`, `body`, `trends`, `checkin`, `session`, `ask`, `sharing`; the last
>   three new in `npm run make:screenshots`, which now takes `ONLY=name,name`); the card
>   illustrations 13 to 19 are no longer shown.
>   No picture carries a "Placeholder" chip any more; real photos can still replace them (sizes and prompts:
>   `design/zamor-handoff/04-images.md`). The app is shown only through real screenshots
>   (`public/img/app/*.jpg`, `npm run make:screenshots`) in a CSS phone frame.
> - **Differences from the handoff:** the voice and heatmap tiles use the real `voice.jpg` and
>   `trends.jpg` (the handoff had none); the form keeps the existing messages from
>   `@/lib/waitlist` instead of the handoff's three new ones (new copy needs the owner's
>   approval); the sports wall and the two quotes are centred as the stylesheet intends (the mock
>   renders them left because of a specificity slip); the zeta mark is the repo's own path.
> - **Motion:** blocks rise in and statements light up word by word, armed only by script and
>   never under prefers-reduced-motion. On phones, cards further along the two sideways rows are
>   revealed when swiped to.


Restyled 2026-10-28 (branch `restyle-website`). **Visual reference:**
`design/vital/reference/website/landing.html` (the VITAL marketing site; the reference file wins
on visuals) with `design/vital/DESIGN.md` sections 4 (motion), 6 (website) and 8
(accessibility). The logged-in app screens are not part of this and keep sections 1–7.

**Look.** Light cream page `#F4F1EC`, ink text `#0F1F1A`, muted text `#4F5D57` (darker than the
reference's `#5C6B65`, which is 4.4:1 on the `#EAE5DC` privacy band), peach `#FF9F6E` and mint
`#8FE3B9` as the only accents (dots, bars, highlights and fills; never text on cream), dark
evergreen bands `#0A110E` (product rail, early access + footer) and an ink ticker band `#0F1F1A`.
Geist 300/400/500/600 for text and Geist Mono for labels and units, self-hosted by the `geist`
npm package (`next/font/local`; no Google Fonts, the CSP is self-only), applied only to the
`[data-theme="site"]` wrapper (`frontend/src/lib/siteFonts.ts`). Large light display headings
(weight 300, tracking −.045em) with one emphasised word in 500; mono upper-case section labels
"01 / The idea"; cards radius 28, photo tiles 24–28, pills 999; glass panels (dark
`rgba(10,17,14,.62)` or light `rgba(255,255,255,.86)` with blur, solid fallback). Photos from
`design/vital/assets/images`, copied to `frontend/public/img/vital/` (Pixabay Content License,
`LICENSE.txt` there), all decorative (`alt=""`), `next/image` with `sizes`, the hero preloaded,
the rest lazy. Text on photos sits on gradients dark enough for AA (hero ≥ .45 black-green at the
heading, ≥ .7 behind body text).

**Motion** (`frontend/src/app/site.css`): hero blocks rise + blur-in with a stagger; the hero
photo settles from 1.12; blocks below the fold rise in when they enter the viewport
(`RevealOnScroll`: content visible without JS, in print and under reduced motion; below 640px
wide the rise has no blur; decorative sketch bars draw only once their block is revealed); the example card's recognised words get a
sweeping highlight; the ticker slides (pauses on hover, focus and with a
Pause button, WCAG 2.2.2); the live dot pulses three times only. Under `prefers-reduced-motion`
nothing animates, the ticker wraps and drops its loop copy and Pause button, and the carousel
buttons jump instead of smooth-scrolling.

**Landing sections in order** (all strings in `frontend/src/components/landing/copy.ts`):

1. Glass pill nav over the hero photo: wordmark (Z mark + "Zamor"), links How it works /
   Features / Simple & detailed / Privacy (from `lg`), **Log in**, **Get early access**.
2. Hero (full-bleed photo): eyebrow "Early access · every sport, tennis first"; H1 "Know what
   training does to your **body.**"; the paragraph and sports line as before; **Get early
   access** and **How it works**. Beside it (below it on mobile) the animated example card
   (the reference's "Autolog"): labelled "Example", the sentence "Tennis for 80 minutes, pretty
   intense, RPE 8.", the understood fields, "Estimated session load · 80 min × RPE 8 · 640 AU",
   "Reported by you · High confidence" (example confidence 0.8). No bar or gauge under the
   number: peach never encodes load.
3. Ticker "Example entries": parsed examples across sports, each "… → est. N AU". Deliberate
   exception to "every estimate shows confidence and source": the ticker is a one-line
   decorative band labelled "Example entries"; the hero and how-it-works example cards carry
   both.
4. 01 / The idea — one paragraph, second half muted.
5. 02 / How it works — clay-court photo with a glass "Example · Tennis practice" panel (90 min,
   RPE 7, Est. 630 AU, "Reported by you · High confidence") and four steps: Describe, Review, Estimate, Compare.
6. 03 / What it does — "What it actually does." bento of real app pieces with the example week:
   the interactive body map with the selected region's card (Estimated, AU, level, change,
   confidence, source) and the decoded example, the dark "Tracked 16 / 9" card, region detail,
   decode, heatmap, region list.
   Phone frames (2026-12-01, `PhoneFrame`): every phone shows the app in its own look (the
   screen carries `data-theme="app"`: dark glass, peach and mint), laid out at the app's 375px
   and scaled to a 300px screen, at one fixed height (560px); longer screens fade out above a
   sketch of the floating tab bar. The grid is two even rows: body map (two columns: the
   region card, the decoded example, the week's Overall load and the "Tracked 16 / 9" card
   beside the phone) + region detail; then decode, heatmap, region list. The phones of a row
   line up at the bottom.
7. 04 / In the app — dark band, horizontal rail of seven photo cards (plain-language logging,
   body-region load, weekly trends, check-ins and soreness, tennis in depth, Ask Zamor,
   coaches/physios/guardians) with Previous / Next buttons (`aria-controls`; at either end
   `aria-disabled` and a no-op, never `disabled`, so keyboard focus stays) and a focusable
   scroll region (`role="region"`, "Zamor features") around the list.
8. 05 / Every sport — full-bleed photo band, "Built for every **sport.**", the sports list.
9. 06 / Two views — "Simple or detailed." two cards.
10. 07 / Privacy (`#privacy`) — sticky "Private by default." and five rows: It shows its
    guesses, Your data is yours, Share by category, Export or delete, It's not a doctor.
11. 08 / Early access (`#early-access`) on the evergreen band — "Want to try it early?", the
    form (email, **I'm 13 or older**, **Join**) in a glass panel, the small print and the
    optional removal sentence. Behaviour unchanged: `source: "instagram"` for `?src=instagram`,
    else `"landing"`; nothing else is sent. Pre-launch checklist as before (privacy notice,
    contact address, neutral age question, double opt-in).
12. Footer on the same band: wordmark, "Estimated training load for athletes. Not medical
    advice.", How it works / Features / Privacy, Privacy notice / Terms of use / Instagram (when
    configured), © 2026 Zamor.

After an account deletion (`/?account=deleted`) the neutral notice sits above the hero text on
a solid cream card with ink text, so it reads over the photo.

**Auth and legal pages** (`frontend/src/components/site/PublicShell.tsx`): same cream, Geist and
wordmark (linking home); page titles in the light display style. Auth pages put the hero photo
and line beside the form from `lg`; legal pages are one reading column. Forms, validation,
flows and routes are unchanged.

**Zamor overrides of the VITAL reference** (these win over the reference and its DESIGN.md):

- The brand is Zamor; the word "VITAL" never appears.
- Only what Zamor does today. Left out on purpose: food/photo meal logging, body or camera
  scans, Mind/breathing, clubs/social/community, device HRV claims, "no streaks" claims, avatar
  testimonials and named sample users. No imports or devices at all (owner decision
  2026-10-28): no Apple Health, WHOOP, Garmin, Health Connect or wearables, no heart rate or
  sleep from devices.
- Photos: adults or no people only; no photo of a possible minor next to body-load copy.
- Every load number shows "Estimated"/"est." and AU (section 1.1; this overrides VITAL rule 6
  "no estimated"), and the example card shows confidence and source. Example values are labelled
  "Example" / "Example entries" / "Example week".
- The load ramp inside the site scope is ordinal ink (`#EAE5DC` → `#0F1F1A`), never red, orange
  or green; peach and mint never encode a load level (no peach bars or gauges near a number;
  peach is only the live dot, the ticker separators, the wordmark bar and transcript highlights).
- No external requests at runtime (fonts and photos are same-origin; `public/img/` is excluded
  from the proxy like `public/icons/`).
- WCAG AA text contrast, 44px targets, visible focus (ink on cream, peach on dark), works at
  375px with 16px gutters and at 1280–1440px without horizontal scroll.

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
- The body figure was redrawn on 2026-10-13 (smooth front and back outlines, 16 body-shaped
  regions); it keeps AC2.5 (numbers on every shape, accessible names with "AU") and the same
  region ids and keyboard behaviour.
- Trends has no "Season" segment; Decode chips use primary/secondary tiers (§7); stat cards are
  "Most loaded / Next highest / Least loaded" (§4).

## 11. Phase 4 (tennis depth)

Same tokens, shell and rules as sections 1-3. Everything here is the athlete's own report or a
deterministic fact; copy lives in `frontend/src/lib/tennis/copy.ts` and follows
docs/SAFETY_AND_LANGUAGE.md (no advice, no judgement of any number, no wear or body wording on
equipment). Surface multipliers and dominant-side shares are unreviewed expert estimates and are
flagged "expert estimate, not yet reviewed" wherever they appear (PROGRESS.md 2026-10-10).

- **History tabs.** `/history` gets a two-tab segmented control (section 3), "Sessions" and
  "Tournaments"; `?tab=tournaments` opens the second (the tournament screen links back to it).
  A session row adds " · 1 match" after the activity count when it has matches (also in its
  accessible name). History stays load-free (no AU, no load wording).
- **Tournaments tab.** "Add a tournament" (full-width secondary) opens an inline card: Name, First
  day / Last day side by side (default today), Surface (optional), Location (optional); saving
  opens the new tournament. Rows are whole-card links: name, then "date range · surface ·
  location" in muted text, newest first.
- **Tournament screen (`/tournaments/[id]`).** Back link "Back to tournaments", the name as the
  H1 with the meta line under it, "Edit tournament" (inline form), the brief card, a Matches card
  (each row: weekday date, then the match summary; links to its session), a "Sessions during the
  tournament" card (sport · duration · surface · match count; links to the session) and
  "Delete tournament" with an inline confirmation ("Its matches stay with their sessions.").
- **Brief ("Before the tournament").** A card of plain facts: a bold "Starts in 5 days" /
  "Started yesterday" line, then "Facts from your own log. Nothing here is advice." with the
  cut-off ("Counted up to ..., the day before the first day."). Two rows, "Last 7 days" and "Last
  28 days": "N sessions, estimated N AU, N matches", the date range, the confidence badge and the
  source badge (every estimate keeps both), and "3 of 4 sessions had a duration and a session RPE"
  when some did not. Then minutes per surface ("Last 28 days on clay: 180 min"), matches on the
  tournament's surface, the previous tournament (linked) with its result counts, a stale-estimate
  note when needed and the session-load formula as a footnote. No AI text, no suggestions.
- **Decode: Matches card.** Shown for tennis sessions (or when the parser proposed matches),
  between the activities and Conditions: "Your own record of the match. It does not change the
  estimated load." Each match is a one-line summary ("Won · 6-4 7-6(5) · vs 4.5 · Clay · Your
  rating 7/10") with Edit / Remove, or its fields while open: Score with the format hint, Result
  chips, Opponent level (free text), "How you rated your play" 1-10 chips (with "Clear rating"),
  Match surface defaulting to "Same as the session (Clay)". A malformed score keeps the match open
  with the format error tied to the field and blocks saving. The score is shown normalised once
  the match is closed. Up to 10 matches.
- **Decode: folded Conditions.** A `<details>` card under Matches, closed unless the parser heard
  weather, so logging stays under 30 seconds. The summary shows "Optional" or the chosen chips
  ("Hot · High humidity"). Inside: Temperature, Humidity and Indoor/Outdoor chip groups, each with
  "Not said" so an answer can be taken back. Context only: never a load modifier.
- **Session detail.** A Matches card (summary rows with Edit / Delete and "Add a match"; no load
  number) and a Conditions card (read-only chips, "Edit conditions" with the same chips; changes
  are corrections like any session field). The summary line reads "N activities · 1 match".
- **Trends: Serves card.** Below "Biggest changes" (removed 2026-12-04, review 4.2) in both Simple and Detailed: "Reported · A
  count you reported, not an estimate.", the total in large type ("80 serves", a count, never AU),
  confidence and source, neutral comparisons ("+15% vs last week", "About the same as your average
  of the last 4 weeks") and a 7-day strip with the number printed under every bar. Never compared
  with a "safe" number.
- **Region detail: side split.** *(Removed 2026-12-04 (medical-biomechanics review 4.2).)* For shoulder, elbow and forearm/wrist only, a "Dominant and
  non-dominant side" card between the delta lines and "Last 28 days": "About 75% of this
  estimated tennis load was on your dominant (right) side" (rounded to 5%), the confidence badge
  and a dashed "Expert estimate, not yet reviewed" badge, plus the unsplit part when some
  exposure has no side estimate. Without a dominant hand the card holds one link, "Set your
  dominant hand on You to see the split". A descriptor only: never "imbalance", never good or bad.
- **Explain sheet.** *(Removed 2026-12-04 (medical-biomechanics review 4.2).)* Neither line below is listed any more; the multipliers are still stored
  with the estimate. A tennis activity on a surface gets "Clay: impact x0.9, expert estimate, not
  yet reviewed" (built from the multipliers stored with the estimate, only those other than 1.0;
  engine 0.3.2: clay and grass change impact only, carpet is "x1 for every load type") and,
  when it has one, "Dominant-side share: 90%, expert estimate, not yet reviewed".
- **/you: dominant hand.** A "Dominant hand" chip group (Right / Left / Not said) with the note on
  what it is used for; saved on tap (`PATCH /auth/profile`). It only names the side, so nothing is
  recomputed.
- **/you: equipment.** An "Equipment" section after the dominant hand: the note "Hours count the
  tennis you logged since the date you set ...", items grouped under Rackets / Strings / Shoes,
  each a card with name, details line ("Pro Staff 97 · 16x19 · 24 kg") and a usage line in whole
  hours ("Restrung 12 hours of tennis ago", "Started using it 2 hours of tennis ago", "Not in
  use" once retired). Actions: "Add a date" (Restrung / Replaced / Started using, date not in the
  future, optional note), "Retire" (confirmation; stays listed) and "Delete". "Add equipment" opens
  an inline form with an optional "Started using on" date. No reminders, no wear wording.
- **Dropped regions.** A region that had load last week and none this week stays listed with 0
  and reads "down from last week, no logged load this week" in the region list and Biggest
  changes: neutral, never "recovered" or "rested".

## 12. Phase 5 (sharing, guardians, shared athletes)

Same tokens, shell and rules as sections 1-3, plus docs/SAFETY_AND_LANGUAGE.md "Privacy" and
"Minors". Copy lives in `frontend/src/lib/sharing/copy.ts`. Nothing on any screen nudges towards
sharing: the create form stays closed behind a secondary "Share with someone" button, and the
line "Sharing is always your choice. A coach can never require it." is shown on Sharing and in
the form. Status is always words plus a shape (filled dot active, hollow dashed waiting, dash
ended), never colour alone. "Must share", "required to share", "have/need to share" are banned.

- **Indicator.** "Shared with 2 people" (a 44px link to Sharing) under the header bar and on You
  whenever at least one grant is active; nothing at 0. Pending grants do not count.
- **Sharing (`/you/sharing`).** Count line, intro, no-pressure line; "People you share with":
  one card per live grant (name, "As your coach", status pill: Active / Waiting for guardian
  approval / Needs review, category chips, "What it's for", "Until <date>"), with Edit (inline:
  category toggles, purpose, end date; for a minor, "Adding something or a later end date needs
  your guardian's approval again."), "Keep as is" for a grant that needs review, and "Stop
  sharing" behind an inline confirmation. Ended grants (Expired / Revoked / Revoked by your
  guardian) are listed last, without actions. Links to "Who viewed what", "Athletes who share
  with you" and (adults) "Guardian".
- **Create form.** Account email (never shown to anyone), role chips (Coach, S&C coach, Physio;
  Family member from 18, with the line "A parent or family member"; Guardian only under 18), one checkbox per category with a plain "what they see / never see"
  line, all off; Wellness and Soreness and pain sit in a separate dashed group headed
  "Health-related, shared only if you turn each on". Purpose (up to 120 characters), end date
  (default 3 months, at most 12 months; the grant ends at the end of that local day, capped at
  365 days from now). Under 18: "Your guardian needs to approve this before it starts." For
  Coach, S&C coach and Physio, a checkbox "Include in my coach's weekly overview" (off; its
  description says it uses Load, and under 18 adds "Turning this on needs your guardian's
  approval."); the same toggle in Edit (turning it on is a widening for a minor). A card with it
  on reads "Included in the weekly overview". Errors in plain words: `family_not_applicable`,
  `grantee_not_eligible`. A guardian-role grant that ended at 18 reads "Ended when you turned 18".
- **Guardian link, minor side** (on Sharing, under 18 only): explainer ("A guardian sees nothing
  about you unless you share something with them here."), "Add a guardian" shows the one-time
  code in large monospace on a lime-tinted card with "Valid until ...", "shown only once" and how
  to use it; a redeemed link reads "<Name> entered your code. Accept if this is your guardian."
  with Accept / Cancel link; during the waiting period "Active from <time>. Either of you can
  cancel before then."
- **Guardian (`/guardian`).** Intro (a link shows nothing by itself), "Enter a code" form (hidden
  for under-18s), "Athletes linked to you": link status, and while active "Waiting for your
  approval" (grantee, role, categories, end date; Approve / Decline with confirmation) and
  "Active sharing" (Stop this sharing with confirmation), "Proposals sent to <name>" (section
  13); Cancel link with confirmation. Redeem errors: 404 "That code didn't work ...", 409
  `guardian_limit` (the API's 2-guardian sentence), 429 "Too many attempts. Please try again in
  about N minutes." from `Retry-After` ("... later." without it).
- **Who viewed what (`/you/sharing/history`).** Newest first: viewer (or "An account that no
  longer exists"), "Coach · Load", time; 50 per page with "Show more"; empty state "No views yet."
- **Shared with you (`/shared`, `/shared/[athleteId]`).** List rows: name, "As their coach ·
  until <date>", category chips. Detail: banner "<Name> shared this with you. Views are recorded
  and visible to them.", a read-only note, chips to pick ONE category at a time (only that one is
  fetched, so the owner's log reflects what was opened): sessions (knowledge-base activity names
  only, never the athlete's own words or the parser's assumptions; confidence and source),
  load (week arrows, Estimated weekly total in AU with confidence and source, vs last week,
  completeness, regions with compact estimates), wellness table and soreness list without delete
  buttons (guidance boxes verbatim), matches ("Self-rating 7/10", no opponent level). No
  messaging, no comments, no inputs. Any denial shows "Nothing to show" with the reason in plain
  words.
- **Privacy copy updated.** You: "... private unless you share them. You control who sees what on
  Sharing."; soreness sheet: "Private unless you share it. You control who sees what on
  Sharing." The landing trust card now reads "Private by default. You decide who sees what. We
  never sell data." (Phase 5 T4b); it avoids the words share/sharing/coach, which the landing
  copy test keeps off the marketing page.

## 13. Phase 5 planning (plans, coach area, weekly overview)

Same tokens, shell and rules as sections 1-3 and 12. Copy lives in
`frontend/src/lib/planning/copy.ts`. A proposal is a planned session, never a message: no
free-text field except the coach's title (up to 60 characters, with a live "12/60" counter;
`invalid_plan` reads "That title can't be used. Name the session in plain, neutral words ...").
Every load number is "Estimated" in AU with a confidence and a source; comparisons describe
("Estimated about 20% more than planned"), never "missed", "failed" or "exceeded". Status is a
word plus the section 12 shape (filled dot accepted, dashed open, dash declined/withdrawn).

- **Today.** Below the composer, a 44px "Plans" row linking to `/plans`, with "2 proposed to
  you" in muted text when proposals are open (no badge colour, no urgency).
- **Plans (`/plans`).** Intro; under 18 a tinted line "Your guardian can see proposals sent to
  you." "Proposed to you": cards with title, "Mon, 12 Oct 2026 · Proposed by Coach Kim", the plan
  ("Tennis · 60 min · Session RPE 6 · Hard" and one row per activity with knowledge-base names),
  status, then Accept (opens "Accept this plan": the Decode review pre-filled, every field
  editable, "Accept and log" goes to the new session), Accept as planned (a status notice "Logged.
  It's in your history with its estimated load." with a link) and Decline (inline confirmation).
  "Your plans" (30 days back to 60 ahead): own plans (Planned / Logged / Dropped; actions Log with
  changes / Log as planned / Drop plan) and answered proposals (Accepted with "Open the logged
  session", Declined, Withdrawn by the coach). "Plan a session" opens the plan builder.
- **Plan builder.** Title with counter, Planned date, "Describe the session" (feeds the parser
  only; the hint says the words are not kept), "Build the plan", then "Check the plan": the Decode
  review without date, notes, clarification, "Remember this", matches or conditions, with the
  overall parse confidence and source, and "Save plan" / "Propose to N athletes".
- **Session detail.** For a session accepted from a plan, a "Planned vs logged" card after the
  estimated load: the plan title, two stats ("Estimated planned session load" / "Estimated logged
  session load", AU, confidence, source), the change line, "Top regions, planned and logged" (3,
  then "Show all regions"; each row Planned / Logged estimates with their confidences and "Not
  in the plan" / "No estimated exposure logged" when one side is 0), a stale note when the logged
  estimate uses an older model, and the label, unit and versions.
- **Coach (`/coach`).** Intro (athletes decide; there are no messages), "Weekly overview" link,
  "Propose a group session" (the builder plus an Athletes checklist of athletes who share Training
  with the caller as coach or S&C coach only, with "A proposal to an athlete under 18 is also
  visible to their guardian."). "Your proposals": title, date, plan, and per athlete the name (or
  "No longer shared" with no status) and "Not answered yet" / Accepted / Declined / Withdrawn;
  "Planned vs logged: <name>" expands the comparison for an accepted copy when the athlete shares
  Load; Withdraw (inline confirmation) while any copy is unanswered. `/shared` links here when
  someone shares with the caller.
- **Weekly overview (`/coach/digest?start=`).** Back link, intro, the line "These are
  descriptions to review, not warnings." on a muted card, week arrows, the cut-off note ("Lists
  changes larger than 30% against each athlete's own history. The cut-off only keeps the list
  short. Listed in a fixed order, not ranked."), then one card per athlete: name, "Estimated ·
  AU", confidence and source, the API's sentences as a list, versions. Empty: "Nothing to list for
  this week."
- **Guardian.** Per actively linked minor, "Proposals sent to <name>": "Every planned session
  proposed to them, copied to you. Read only." and read-only rows (title, date, "Proposed by
  ...", status, plan). Nothing while the link is pending or cooling off.

## 14. Phase 6 (connected data, recovery, patterns, Ask Zamor, your data)
As built 2026-10-11; copy lives in `frontend/src/lib/{integrations,recovery,insights,ask,account}/copy.ts`.
- **Entry points:** Today shows "N workouts to review" only while imports wait, and "Ask Zamor about
  your training"; Trends has "More from your data" (Recovery, Patterns); You has "Connected data" and
  "Your data".
- **Connect data (`/you/connections`):** how-to steps, the privacy lines, a `.zip`/`.xml` picker
  with progress and Cancel, results as plain counts, an honest Health Connect note, delete imported
  values behind a confirm step.
- **Review workouts (`/you/connections/workouts`):** "Imported workouts don't count until you confirm
  them." at the top; tabs To review / Linked / Added / Ignored; Link (suggested or picked session, the
  watch-duration checkbox off by default), Add as session (RPE required), Ignore; "From Apple Health"
  with the confidence badge.
- **Recovery (`/recovery`) and Patterns (`/insights`):** neutral palette only, never red/green; the
  engine sentence verbatim, "the middle half of your last 28 days" or "Not enough data yet",
  "Measured" / "Association" labels with source; the count behind each ("From N days" on
  Recovery; on Patterns the engine's sentence itself, "Across N weeks in your log, ...") instead of
  a confidence badge (since 2026-12-04); sparklines are hidden from screen readers with a text summary.
- **Ask Zamor (`/ask`):** opt-in disclosure first (verbatim from the safety review), under-18 line,
  300-character box, answers with citation chips; crisis and wellbeing texts render on a calm card
  without chips, helpline numbers tappable but the text unchanged; no browser storage.
- **Your data (`/you/data`):** JSON / CSV / PDF export; deletion on its own page with what goes, an
  export-first link, password, typed DELETE and a final confirm; no "danger" wording.

## 15. Connected apps (WHOOP, Garmin)
As built 2026-10-12; copy in `frontend/src/lib/integrations/copy.ts`.
- `/you/connections` opens with "Connected apps": one card per provider, plain names and no logos,
  a status pill (Not connected, Connected, Reconnect needed, Access ended, Not available yet),
  "Connected on" and "Last updated" lines, the provider's what-we-use line, and Connect / Sync now /
  Disconnect buttons. The Apple Health file import follows below it.
- Connecting starts with an inline consent step: what Zamor keeps, and what the provider also sends
  that Zamor doesn't keep or show (WHOOP Recovery and Strain; Garmin Body Battery, stress and
  readiness), "Workouts don't count toward
  your load until you confirm them.", the last-N-days line (from `backfill_days`) and the under-18 line.
- Disconnecting is an inline step with "Keep the data already added" selected by default; each
  provider card also offers "Delete <provider> heart rate and sleep values" whenever that source has
  stored values, even after disconnecting.
- Sources appear as "From WHOOP" / "From Garmin" / "From Apple Health" on workout and recovery
  cards; the two HRV cards are titled "(RMSSD)" and "(SDNN)" and are never combined.

## 16. Phase 7b (teams, the shared record, supporter home, VITAL app look)

### 16.1 The logged-in app in the VITAL look (owner 2026-10-28)

The `(app)` route group is wrapped in `[data-theme="app"]` (`frontend/src/app/app.css`), the
dark "spatial glass" look of `design/vital/DESIGN.md` §1–5. The public website (landing, auth,
legal) keeps its light look (§8). Zamor rules win: the brand is **Zamor**, AU / confidence /
source stay (VITAL rule 6 does not apply), and VITAL features we have not built (food, scans,
mind, social) are not shown.

| Token | App value | Role |
|---|---|---|
| `--background` | `#0A110E` | evergreen canvas, lit by the screen's photo blurred 90px (`AppAmbient`) under a vignette |
| `--surface` / `--surface-solid` | `rgba(255,255,255,.06)` / `#121A16` | glass tiles / sheets and menus |
| `--surface-muted`, `--border` | 9% / 12% white | tracks, hairlines |
| `--foreground`, `--muted` | `#F2EFE9`, 66% of it | text (17:1, 8:1 on the canvas) |
| `--primary` | `#F2EFE9` on `#0A110E` text | the primary button and the active nav slot (VITAL rule 8) |
| links (`a.text-primary`) | mint text `#BFF2D6` | links and text buttons |
| `--accent` | peach `#FF9F6E`, dark text 9:1 | load: the change pill, the + button (breathing), the info mark |
| `--primary-soft` | mint 12% | selected states, notices |
| `--load-*` | `rgba(255,255,255,.07)`, `#473426`, `#84583E`, `#CE835B`, `#FF9F6E` | ordinal load scale in peach; text on each is 5:1 or better |
| `--error` | warm text `#FFC4A3` | form errors only (no red, VITAL rule 2) |
| `--focus` | mint `#8FE3B9` | focus ring |

Type: Geist and Geist Mono (self-hosted, the `geist` package, same as the website). Numbers
are light (300) and tight; headings are not italic; labels above metrics are mono, uppercase,
10.5px, spaced. Tiles are 24px radius with a hairline inner border and the inner top highlight.
Header and floating tab bar are glass (`backdrop-filter`, solid fallback); the tab bar is a
68px pill, the active slot a light circle at 9% white, the + a 56px peach circle raised with a
4px canvas ring. Motion: blocks rise out of a slight blur on enter, the ambient photo drifts,
the + breathes; `prefers-reduced-motion` turns all of it off with the layout unchanged.

### 16.2 Supporter home and navigation (AC7b.12)

Signup asks "How will you use Zamor?" first (As an athlete — default / As a coach or staff
member / As a parent or guardian, each with one plain line; hint "This only picks your home
screen. Every account can log its own training."). Under 18 a supporter choice is refused by
the API (`403 adults_only`) and the form says "Coach, staff and parent accounts are for people
aged 18 or over. Choose “As an athlete” to continue." Staff and guardian accounts land on
`/home` after signup and login (an explicit `?next=` wins); athletes on `/today`. `/home`:
"Hi, <name>", Your athletes (role, categories, until), Waiting for you (sharing and team
invitations), Your teams, Restriction summaries for you (staff), Weekly overview (staff) or
Your linked athletes (guardian), Your own training ("Open your log" → `/today#log`).
Supporter navigation: Home · Today · + · Teams · History. `/you` offers the same question to
adults (`PATCH /auth/profile`). The wordmark links to the account's home.

### 16.3 Teams, the athlete page and records

- **Team switcher** in the header (adults with at least one team): a pill with the current
  team's name or "Teams", opening a list of teams and "All teams"; Escape closes it.
- **`/teams`**: team invitations (Join team / Decline), Your teams (name, organization, role,
  status), Add a team (admins), Create an organization, "When a membership ended" (transition
  reports). Copy says joining a team shows the person's name and role to the team and shares no training, wellness or health information unless they choose to.
- **`/teams/[id]`**: People (Staff, Athletes; names, roles, statuses only; an athlete sees the
  staff and themselves), Invite someone (roles the inviter may invite), Invitations waiting
  (Withdraw), Seasons (Add season for admins and managers), Pause / Resume / Remove (admins and
  managers, never their own row), Leave team with a confirm that says sharing through the team
  stops at once.
- **Transition report** (AC7b.6), shown at once after leaving and at
  `/teams/transitions/[membershipId]`: "Sharing that ended" (person · role, categories, "Was
  shared until <date>. Ended <date>."), "Restriction summaries no longer visible" (recipient,
  "Was visible until <date>."), and the API's fixed records note.
- **Athlete page** `/shared/[athleteId]`: tabs Overview (training, load, matches) · Timeline
  (records, "Write a note") · Health & Recovery (wellness, soreness, health notes) · Team &
  Access (each sharing: personal or through which team, role, categories, until). A tab exists
  only when it has something the viewer may see; tabs never show counts. An empty timeline says
  "Nothing shared with you yet."
- **Record editor**: kind (only what the viewer may write; clinical and sport-psychology notes
  only while `GET /records/capabilities` allows them, AC7b.8), context (personal or a team),
  date, the note or, for a restriction summary, up to 5 lines with the hint "Coaches see only
  these lines and the dates. Write what the athlete can and can't do, with dates …", the period
  and the recipients (only people holding a restriction-summary grant in that context, P7-D14).
  Saving makes a draft ("only you can see it until you approve it"). A `404` reads "This isn't
  available for this athlete." with no reason.
- **Record detail** `/records/[id]`: status in words, version, author and team, "Written by a
  person, shown as written. <source>.", actions (Approve, Write a new version, Archive, Delete
  draft; for the athlete, Delete this record with "Copies the author already downloaded or keeps
  elsewhere are outside Zamor." and, for a summary, "The coaches it was shared with will stop
  seeing this restriction."), and Versions (every version, status in words, "Latest").
- **Share dialog** (a sheet, "Check before you share"): "Coaches see only these lines.", who
  will see it (names and roles), what they will see (from the API's `fields_shown`), the lines,
  "From <date> until <date>. It stops being visible after that date.", "They never see a
  clinical note."; "Approve and share" sends back exactly what was shown.
- **"Your record"** `/records` (adults): every record about the athlete they may read, search,
  and writing their own practice notes.

### 16.4 Desktop web app (2026-12-01; rebuilt the same day from `design/zamor-handoff-v3`)

Target: `design/zamor-handoff-v3/web-today.html`, `web-body.html`, `web-log.html`,
`web-ask.html`, `web-history.html` and the "desktop layout" block at the end of `zamor-web.css`
(mocks at 1440 wide). One responsive implementation: below `lg` (1024px) the phone layouts of
16.7, from `lg` these. Same components, same open, card-free style. **The earlier desktop shell
is gone**: the glass top navigation pill, the bottom log dock (`LogDock`, deleted) and the
12-column bento rows of Today and Body. The bullets further down that describe them (bento
screens, briefing card, session rows) are kept for history; where they disagree with this
section or 16.7, those win.

- **Top bar** (`AppHeader` + `BottomNav`; handoff `.wnav`): 76px, 48px gutters, scrolls with the
  page. Left the wordmark (22px; it opens the public website, `SITE_HREF`, named "Zamor
  website"). In the middle the primary navigation, the same `nav[aria-label="Primary"]` list as
  the phone tab bar, as text links: Today, Body, Trends, History and **Ask Zamor** (supporters:
  Home, Today, Teams, History, Ask Zamor); the current one is white with a 2px peach line under
  it and `aria-current="page"`. Right the team switcher (adults in a team), the peach **"Log a
  session"** pill with a + (the existing name of the + button; it goes to `/today#log` and
  focuses the composer, from any screen) and the profile button (16.7). The tab bar's + and the
  phone's Ask Zamor icon button are not shown. Below 1280px the links sit right after the
  wordmark instead of centred.
- **Main**: the whole width of the window with 48px gutters on every screen (owner 2026-12-04,
  "use the whole screen"; the 1296px, 944px and 764px limits named below are gone), 36px above and 64px below. Type steps up: body 16/22,
  page title 56/60 at −0.045em, tabs 18px, small stats 36/40.
- **Today** (`.app-today`): two columns with a 72px gap. Left: date, title, Simple / Detailed,
  "Weekly total · est." at 120/108 with the change pill beside the number, and in Detailed the
  facts under it, a hairline, and the day bars (150px tall, up to 460px wide). Right: the body,
  690px tall, with "Carrying the most" top left and the Low to High scale and "Open body ›"
  bottom right (below 1280px the figure moves right and the scale sits under the list); in
  Detailed the view tabs, a hairline and the two stats (4-week comparison, briefing). Simple still
  hides everything marked `app-detail-only`. Under the two columns, full width: every region,
  the legends, the whole-body stat, the highlights and the region list (Detailed), then the
  composer (left) with the check-in, shortcuts and recent sessions (right).
- **Body** (`.app-body`): three columns. Left: the "Exposure by region" eyebrow with its info
  control, the title, Front / Back / Left / Right, the scale. Middle: the figure, 730px. Right:
  "Whole body (systemic) · est.", "Carrying the most", "All regions 21", separated by hairlines.
  Under them, in one 944px column: the week selector, Simple / Detailed, soreness and the rest.
- **Decode session** (`.app-decode`): two columns. Left: "‹ Back to text", the title, "What you
  wrote" and the text at 36/44, the flow line, the chips. Right: "Here is what we understood",
  the fields two-up (values 26/32), the activities, a hairline, then "Add to my body load" with
  the "nothing is saved until…" line beside it (in the flow, not pinned).
- **Ask Zamor**: one 764px column, the wave 110px, the question at 44/52.
- **History** and every other screen: one 944px column; session rows are one line (sport, date,
  detail, chevron).
- **Trends** (no mock): the `.app-bento` grid with the same open groups.
- **Changes of 2026-12-04 (owner: "use the whole screen", then the review list):** no width limit
  on any screen. In Simple, Body puts the week, the view and the soreness control in the left
  column under the title, and Today puts the check-in and the shortcuts in the left column under
  the total. You flows its sections into two columns. "All regions" is two columns from `lg`.
  The "older rule set" notice with Recompute is on Today only (and on a session). Beside the
  body figure on Body, "N of M activities matched" links to "Not included yet". On the Trends
  week grid, a day without a session prints its mark ("Rest", "–", "·", keyed under the grid)
  instead of 0. A whole-body dash says "No earlier week to compare with yet".

Earlier notes (superseded where they describe the pill, the dock, glass tiles or bento rows):

- **Width**: content up to 1320px with 32px gutters. A screen whose root has `app-wide` lays
  out as a 12-column bento (`.app-bento`, gap 14px, children `app-span-4…8`); every other
  screen stays one 44rem reading column, centred.
- **Type**: `h1` is the light display style (60px / .92 on bento screens, 44px on reading
  screens, 28px on mobile) with the key words in 500 ("Your body **this week**"); eyebrows and
  every upper-case text are mono labels (10.5–14px, .12em); buttons and filter chips are pills;
  tiles are 26px radius on mobile and 30px from `lg`, and brighten their hairline on hover.
- **Bento screens**: Today (title + Simple/Detailed; Overall load 7 + Briefing 5; body map 7 +
  At a glance and Day by day 5; composer 7 + check-in, shortcuts and recent sessions 5), Trends
  (title + week and view controls; Overall load 5 + heatmap 7; changes and serves 6 + 6; the
  Detailed blocks in halves), Body (title + controls; map 7 + soreness, regions and unmapped
  drills 5), supporter Home (two columns of tiles). The region detail and all other screens are
  reading columns.
- **Briefing card** (`BriefingCard`, Today, all widths): the VITAL photo briefing card. Label
  "Briefing", "**N sessions** on M days this week.", "Latest: <date>, <sport>." and a light
  pill "Weekly trends →". Counts only, no load number (those stay on Overall load with their
  confidence, source and info control). Photo decorative, under a gradient dark enough for AA.
- **Day by day** (`WeekBars`, Today, all widths): seven bars, mint per logged day, the highest
  day peach with a glow, a thin line where nothing was logged, and the week's average per day
  (days with nothing logged count as 0) as a light line. One `role="img"` named with every
  day's value in AU and the highest day; the legend is "Load per day (AU)" / "Highest day this
  week" / "Average per day". Peach here marks the largest bar, in words too, not a level. The
  tile has the info control "About Day by day this week" (method, confidence, source; AC7b.13).
- **Session rows** (`SessionListItem`): the sport as the title, the date as a mono label, the
  duration and counts as the muted line, a chevron.
- **Motion** added: bento blocks rise in with a 60ms stagger, the dock rises in, bars grow from
  the base, progress bars fill from the left, the briefing photo settles, buttons press to .97.
  All off under `prefers-reduced-motion`.

Not built from the VITAL references (no such feature in Zamor yet, 16.1): Fuel, Health, Mind and
Social tabs, goal rings, body scan, sleep / heart-rate / protein metrics, search and
notifications. Peach marks the highest day in the bars as in the reference; level colours on the
body map and heatmap keep the ordinal peach scale of 16.1.

### 16.5 Seamless look, the 3D body and the wave (2026-12-01, after the owner's VITAL app)

Source: the owner's VITAL app (`Wellness/The world of wellness`, `public/js/avatar3d.js`,
`public/js/vt/components/AssistantWave.js`, `public/css/vital-assistant.css`), from which the
body renderer and the wave are ported.

- **Seamless, fewer boxes.** Inside a screen a card is no longer a box: no fill, border or
  radius, only a hairline above it and air around it (`[data-theme="app"] main .shadow-card` in
  `app.css`). Boxes remain where a surface means something: sheets and menus, the photo briefing
  card, the coloured highlight tiles, form controls, the navigation and the dock. The 16.4 bento
  grid keeps its columns; its tiles lost their chrome.
- **The body is the 3D silhouette** (`Body3D`, three.js, the MakeHuman CC0 mesh in
  `public/models/`): a dark, softly lit figure on which each region glows from deep amber to
  light peach by its share of the largest region, a heat map on the body itself, with a Low to
  High scale under it. Front / Back / Left / Right buttons turn it; it can be dragged, and
  tapping a region selects it. The canvas is a named image that takes the arrow keys.
  Beside it every region is a row that is a real control (name, level dot, number;
  `role="button"`, the same accessible name as before: value, AU, level, confidence), so the
  picture is never the only way to a value (section 1.4 still holds: never colour alone).
  `BodyMap` picks the figure: 3D where WebGL is available and a frame draws in under 120 ms,
  otherwise (no WebGL, a software renderer, the server render, the public landing page) the drawn
  front and back figures of section 5. The mesh's head, neck, upper arm, hand, shin and foot
  are lit only once the knowledge base has those regions (KB 0.5.0).
- **Ask Zamor is the wave** (`AssistantWave`): layered peach, mint and light waveforms above
  the title "Ask **Zamor**"; idle they breathe, they tighten while a question is being typed and
  ripple while an answer is worked out; decorative (`aria-hidden`), one still frame per state
  under reduced motion. The question is typed straight onto the canvas (large light text, a
  hairline under it, mint on focus); the asked question is shown large and right-aligned with no
  bubble, the answer under a small wave glyph with no box. The wave glyph also marks the Ask
  Zamor shortcut.

### 16.6 Heat colours, Simple and Detailed, voice (owner, 2026-12-01)

- **One hue since 2026-12-04** (owner approval of `docs/research/medical-biomechanics-review.md`
  step 1, section 3.4; supersedes the green-to-red scale described in the rest of this bullet):
  the five levels are one warm sand hue, the website's cream-to-ink ramp turned for the dark
  canvas, from faint (None, `#33302B`, 1.5:1 on the canvas, 1.9:1 against Low) to strong (Very
  high, `#F2E8D8`): `--load-*` and `.app-heat-scale` in `app.css`, `GLOW_STOPS` in
  `avatar3d.js`, `.lv-*` on the Science page. On the near-black canvas "more" is lighter, so
  the ramp runs dark to light. Never red, orange or green; text on each swatch is 5.9:1 or
  better (light text on None and Low, dark on the rest). The Science page describes the shades
  instead of explaining that red is not a warning. Tested in `src/lib/load/loadScale.test.ts`.
- *Before 2026-12-04:* **The load scale is a heat map from green to red** (owner decision; supersedes "never red,
  orange or green" of sections 1 and 16.1 for the app; the public website keeps its ink ramp).
  Green = nothing, then yellow-green, amber, orange, red = the most loaded region or cell of
  the period (`--load-*` in `app.css`, the 3D body's `GLOW_STOPS`). It stays relative to the
  athlete's own period and is never the only cue: every region still prints its number, its
  level word and "Levels are relative to your other regions this week." Red means "most of
  this week's load", not a warning; no copy may say otherwise (SAFETY_AND_LANGUAGE).
- **Simple is minimal, Detailed is precise.** A screen sets `data-view` on its root; whatever
  explains, compares or lists carries `app-detail-only` and shows in Detailed alone.
  - Today, Simple: the weekly total (one large number, its change pill and its info control),
    the body, "All regions" and "Check in" as one-row disclosures, and the composer. Detailed
    adds last week and the 4-week line, confidence and source badges, completeness, the
    briefing, the three highlight tiles, the day-by-day bars, the legends, the whole-body stat,
    the shortcuts and recent sessions.
  - Body, Simple: the body (the region silhouette, level words), "Carrying the most", drills to
    match and soreness. Detailed is a different body: the anatomy model with every muscle and
    tendon coloured by its own estimate, with zoom-ins and a detail card (section 16.13), plus
    the load-type filter, the legends and every region as a row.
  - Confidence and source are never dropped: in Simple they are one tap away in the info control
    beside each number (CLAUDE.md rule 3).
- **Disclosures** (`.app-disclosure`, native `details`): a quiet row with a plus that opens what
  is behind it. The daily check-in is one row until tapped.
- **The composer** is written straight onto the canvas (large light text over one hairline); the
  mic is the peach, breathing record button.
- **Voice** (`VoiceOverlay`): while the mic is on, a dialog covers the app: "Listening", one line
  on where the audio goes, the words large as they are heard, the wave moving with the voice,
  and two buttons, Edit as text and Review (parse and review; nothing is saved without the
  review). In the iPhone app the phone's own speech recognition feeds it (`SpeechBridge`). Ask
  Zamor has the same mic.

### 16.7 The handoff app look: open layout (2026-12-01, `design/zamor-handoff-v3`)

Target on phones: `design/zamor-handoff-v3/zamor-app.css` and `app-today.html`,
`app-detailed.html`, `app-body.html`, `app-log.html`, `app-ask.html`, `app-history.html` (390 x
844); from `lg` see 16.4. A restyle only: every route, data source, calculation and string of
16.1 to 16.6 stays. Where this section and 16.1, 16.4 (old notes) or 16.5 disagree about colour,
type or a component's look, this section wins. The first handoff of the same day drew solid
cards; the revision replaced them: **the layout is open. No cards, boxes or bordered tiles.
Content sits directly on the background, grouped by spacing and a few fading hairlines. Do not
reintroduce card containers.** The public website is untouched.

| Token (`[data-theme="app"]`, `src/app/app.css`) | Value | Role |
|---|---|---|
| `--background` | `#0A0A0B` | near-black canvas under `.app-glow`: a peach radial from the top right and two blurred blobs (peach, mint) that drift over 14s and 19s; still under reduced motion |
| `--surface`, `--surface-muted` | `#141416`, `#1C1C1F` | only for what floats over a screen (menus, sheets, popovers); inside `main` `--surface` is `transparent` |
| `--app-sep` | white 14% fading to 0, left to right | the hairline between groups (`.app-sep`) |
| `--app-row-line` | white 7% | the hairline between list rows |
| `--app-field-line` | `#8A8A90` (5.7:1) | the underline of an editable field and the outline of secondary buttons, option chips and option rows (a control's boundary needs 3:1) |
| `--foreground`, `--muted` | `#F5F5F2`, `#9A9AA0` | text (18:1, 7:1) |
| `--primary` | `#F5F5F2` on `#0A0A0B` text | white pill links, "Ask" |
| `--accent` | peach `#FF9B6A`, text `#1A0E07` (9:1) | the primary button, the + button, the mic, the change pill, the selected tab's line or dot, the highest day, list icons |
| `--focus`, `--app-link` | mint `#8EE6B8` (13:1) | focus ring (2px), links, text buttons, the switch when on |
| `--load-rest … --load-very-high` | `#33302B`, `#615A50`, `#958B7C`, `#C8BCA9`, `#F2E8D8` | the load scale, one sand hue from faint to strong (16.6, changed 2026-12-04): relative, never the only cue; text on each is 5.9:1 or better |
| `--error` | warm text `#FFC4A3` | form errors only |

Type: Geist 15/20 at −0.01em, Geist Mono for labels. Page title 30/34, 500, −0.035em, with the
quieter half in `.dim` (muted, 400): "Your body *this week*", "Body *load*", "*Ask* Zamor".
Every upper-case text is a mono label, 11/14 at .08em. Gutters 24px, 14px between groups.
Motion: the glow drifts, the + and the mic pulse, bars grow, blocks rise on enter; all off under
`prefers-reduced-motion`.

How the open layout is enforced (app.css): `Card` and every `rounded-card` / `rounded-chip`
container inside `main` lose fill, border, radius and side padding; a `shadow-card` block
starts with the fading hairline instead; tinted notices and selected rows become text with a 2px
rule on the left (mint, peach for assumptions, warm for errors); rows that are links get a row
hairline. Controls keep their shape (buttons, option chips, selectable option rows), and so
does whatever floats over the page (`[role="dialog"]`, `.app-menu`).

Shared pieces (built once, used on every screen):

- **Top bar** (`AppHeader`, 60px, padding 0 14px 0 24px): the wordmark with the peach zeta (opens
  the public website); on the right the team switcher (adults in a team), the **Ask Zamor icon
  button** and the **profile button**, both 44px targets with no circle behind them. The
  profile button (`ProfileMenu`, the first letter of the name, named "Profile menu" and
  described by the athlete's name) is a disclosure (`aria-expanded`, `aria-controls`; Escape and
  a click outside close it, Escape returns focus) that opens the link to `/you` (name +
  "Profile") and a real **"Log out"** button. `/you` keeps its own Log out button. The bar
  scrolls with the page.
- **Floating tab bar** (`BottomNav`, below `lg`): a 68px pill (`rgba(18,18,20,.55)`, blur 24px,
  no border), columns `1fr 1fr 68px 1fr 1fr`, 52px tabs (20px line icon over an 11px label); the
  current tab is light with a 4px peach dot under its label (and `aria-current`); in the middle
  the 56px peach **+**, pulsing. `.app-fade` darkens what scrolls behind it so the labels keep AA.
- **Underlined text tabs** (`SegmentedControl` `.ui-seg`; `.app-seg` for toggle-button groups
  such as Front / Back / Left / Right): 17px text, 24px apart, 44px tall, the selected one white
  with a 2px peach line under it. Still `role="tablist"` / `aria-pressed`.
- **Stat number** (`LoadStat`, `.app-num` 56/56 and `.app-num2` 28/32): a mono label, the number
  with its unit set small and muted, its info control, and (Detailed) the chips. A number in AU
  has " · est." after its label ("Weekly total · est."); the info control still carries method,
  confidence and source (AC7b.13: the word "Estimated" is still not printed).
- **Chips** (`ConfidenceBadge`, `SourceBadge`, `.app-pill`): plain 13px grey text with one "·"
  between neighbours; the change vs last week stays a peach pill; "How was this calculated?" is
  mint text with a 44px tap area.
- **Inline label / value pair** (`Input`, `Select`, `TextArea`, `.ui-field`): a mono label over
  the value (20/26, medium), no box. An editable value keeps one underline (`--app-field-line`)
  that turns mint and thickens on focus.
- **List row** (`.app-item`: `SessionListItem`, the Plans, Ask Zamor and workouts-to-review
  shortcuts): 66px, a peach line icon (`SportIcon`) with no tile, two lines, a chevron, a
  hairline between rows; the title turns peach on hover.
- **Primary button** (`Button` primary): peach pill, 52px, dark text; the white variant
  (`app-cta-white`) is "Ask". Secondary buttons and option chips are outlined pills, no fill.
- **Disclosure** (`.app-disclosure`): a row under a hairline with a plus.

Screens at 390 x 844:

- **Today, Simple**: date eyebrow, title, Simple / Detailed, the weekly total (56px number, the
  change pill at the top right, the info control), then the body: the live 3D figure, 230 x
  430, bleeding 26px past the right gutter over a soft halo, and on the left a 150px column with
  **"Carrying the most"** (the four regions with the most load from `rankRegions`: short name, a
  dot in the level's colour, the level word; "Each level is relative to your other regions this
  week."), and at its foot the Low to High scale, "Open body ›" and the map's info control (its
  panel opens as a popover under the figure). Below the handoff's content: "All regions", "Check
  in", the composer (text, date, mic, Parse), Plans / Ask Zamor / workouts to review.
- **Today, Detailed**: the total with the confidence and source chips, "How was this
  calculated?", the hint and last week's line; a hairline; the **day bars** ("Day by day this
  week" with "N of 7 days logged" beside it: a 10px fully rounded bar per logged day, the highest
  in peach, a 10px dot for a day with nothing logged, a dashed mint average line, the legend,
  "Days with nothing logged count as 0…"); a hairline; two stats side by side with no boxes,
  **"vs 4-week average"** (only when the baseline exists) and **Briefing**; then the body with
  "Carrying the most", Front / Back / Left / Right, every region as a control, the legends, the
  whole-body stat, Regions at a glance and All 21 regions.
- **Body**: the "Exposure by region" eyebrow (with the map's info control) above the title, the
  view tabs, the figure (392px), the Low to High scale, a hairline, then two stats: "Whole body
  (systemic) · est." and **"All regions 21"**, a button (`aria-expanded`) that opens the region
  controls. Below: the week selector and Simple / Detailed, "Log soreness or pain", Regions at a
  glance (or the region list in Detailed), drills to match, Soreness and pain.
- **Decode session**: no tab bar (hidden with `:has([data-decode])` below `lg`); "‹ Back to
  text" in mint, the title, the mono label "What you wrote" over the text as large quoted text
  (23/30), the mono flow line, the chips, a hairline, "Here is what we understood" and the
  session fields as label / value pairs two-up, the activities, and "Add to my body load" as a
  peach button that stays at the bottom of the screen (`.app-savebar`) under "Everything is
  editable; nothing is saved until you tap…".
- **Ask Zamor**: the wave (84px), the centred title, "Your question" and its hint, the question
  written on the canvas at 26/32 over a 2px mint line, the mono counter, the white "Ask" pill and
  the peach mic, the questions left, a hairline, then the on/off switch row with no box.
- **History**: title, Sessions / Tournaments, then the sessions under mono week labels ("This
  week", "Last week", or the week's date range) as list rows.
- **Trends** (no mock) and every other screen (You, Plans, Teams, session detail, …): the same
  pieces on the open layout; the heatmap keeps its coloured cells (data, not containers).

Left out, or different from the handoff, and why:

- **"Est. load · 140 × 7 = 980 AU" on Decode is not built.** The draft has no load: the engine
  computes it only once the session is saved (CLAUDE.md rule 1, the load never comes from the
  client), and the parse response carries no estimate. It appears on the saved session as before.
- **"Step 2 of 2" on Decode is dropped**: the flow is not two fixed steps (a clarification can
  re-parse, and the same review serves plans).
- **No new copy.** "You said" is shown as the app's existing "What you wrote"; "Log session" as
  the existing "Log a session"; the ask line "Answers cite the sessions they used." is not added.
  Labels differ from the mocks where the app already has words: "Body load" (mock "Body"),
  "Above / Below last week · ±N%" (mock "−20% vs last week"), "Day by day this week" (mock
  "Est. AU per day"), the 4-week stat shows the existing sentence (mock "+10% about"), dates
  keep the year. The one added sentence is "Each level is relative to your other regions this
  week." beside the level words (the rule of 1.4), and "Carrying the most", "Open body" and
  "vs 4-week average" come from the handoff.
- **Info controls stay** beside every load number (the mocks show none), so confidence and source
  remain one tap away in Simple.
- **The body on Today is not one big link**: the 3D body is interactive (a tap opens that
  region), so only "Open body ›" links to Body.
- **Decode's fields are editable** (the mock shows read-only values), so each has an underline
  and labels carry "(optional)"; the activities, matches and conditions follow them.
- **Body**: the week selector and the Simple / Detailed tabs (not in the mock) sit under the
  figure and its stats.
- **Simple keeps what the mocks omit** (the composer, voice entry, the check-in, the shortcuts,
  "All regions"), below the mocked content.

### 16.8 Accuracy and noise, batch 1 (2026-12-02)

Presentation and disclosure only: no load formula, knowledge-base weight, level threshold, heat
colour or unit changed. Reasons: `docs/research/app-data-audit.md` (findings A1, A6, B1, B2, B3,
C1 and its noise list) and `docs/research/athlete-load-monitoring-evidence.md` (sections 1 and
4). The look of 16.7 is unchanged. Where this section and an earlier one disagree about what a
screen shows, this section wins.

- **What regional exposure is.** Every info control and explanation of a regional value says:
  an estimate of how much each body region was involved, from expert-set weights for each
  matched activity; "It has its own scale: it does not add up to your session load, and it is
  not a measurement." The words "shared across body regions" and "the part of each session's
  load" are gone. The 3D body's hint reads "Drag to turn the body. The colour shows how
  each region's estimate compares with your other regions this week."
- **Sessions that count as zero.** On Decode session and when editing a session, while the
  duration or the session RPE is empty: "This session will be saved, but it cannot be counted in
  your load until it has both a duration and an effort rating (RPE)." Saving is never blocked.
  Under the weekly total (Today and Trends, both views): "N session(s) not counted: no effort
  rating or duration" with a link to each such session ("Wed 7 Oct · Tennis"). In "Sessions
  this week" such a session reads "Not counted" instead of an AU value. A shared view shows the
  count without links.
- **The current week is not compared with a full week.** While the shown week is the current
  one: the label reads "Weekly total · so far · est.", there is no change pill, no 4-week line
  or tile, and no percentage on any region row, in "Biggest changes" or on the Serves card.
  Instead: "This week is still in progress, so it is not compared with full weeks yet." and
  last week's total as plain context in both views ("Last week: 630 AU, from 1 session").
  "Biggest changes" says "This week is still in progress. Changes are shown once the week is
  complete." Completed weeks are unchanged.
- **Honest baselines.** The 4-week sentence names the number of weeks it is built from when
  there are fewer than four: "your average of the 2 logged weeks in the last 4", "the 1 logged
  week in the last 4"; with none, "No earlier weeks to compare with yet." Above the rolling
  averages, until 28 days of data exist: "Still settling: fewer than 28 days of data."
- **Confidence where it belongs.** The confidence badge and dots appear only beside regional
  values. The weekly total, last week's total, the day bars and strip, the rolling averages, the
  sport mix and the sessions list show their source ("Reported by you") and no confidence; the
  logging completeness sits with the weekly total. Their info control says under Confidence:
  "Not rated here: this number uses the minutes and effort ratings you logged, so it is as
  complete as your log. The confidence of the body-region estimates is shown with those
  estimates." "How was this calculated?" still shows the week's confidence, labelled
  "Body-region estimates".
- **Once per group.** A list of regions shows one confidence for the group above its rows
  ("Confidence of these region estimates: Medium confidence") on Today, Body and the session
  card; each row's own confidence is in its info control. This replaces "confidence dots on
  every row" in sections 1.1, 5 and 16.
- **Removed from the screens.** Monotony and Strain (Trends Detailed; still in the API); the
  three stat cards "Most loaded / Next highest / Least loaded" on Today and Body ("Carrying the
  most" names the top regions instead; on phones Body Simple shows that list where the cards
  were); "P% complete" beside "N of 7 days logged"; the second
  "N of 7 days logged" beside the day bars and the days count in the Briefing ("**N sessions**
  this week."); the knowledge-base and engine version line at the foot of Today, Body, Trends and
  the session load card (the versions are in "How was this calculated?" under "Rule set").
  Insights, Recovery, the coach digest and the plan comparison keep their version line: they
  have no explanation sheet to move it into.

### 16.9 Accuracy, batch 2 part A: region levels against the athlete's own weeks; no AU for regions (2026-12-02)

Reasons: `docs/research/app-data-audit.md` A3 (every week had a "Very high" region), A4 (regional
values printed to the unit although every input is coarse) and A1 (two scales both called AU).
Maths: docs/LOAD_MODEL.md section 6.15. The band cut-offs, the colours and the layout are
unchanged; only the denominator and what is printed changed. This section replaces "relative to
the largest region this week" in sections 1.4, 4, 5 and 6 and "N AU" for regional values
everywhere.

- **The reference.** A region's level, colour and percentage are its value over the athlete's
  highest region in the shown week or the logged weeks among the 4 before it
  (`WeeklySummary.regional_reference`). A light week no longer reaches the top band; the top
  band means "about as much as any region carried in a recent week".
- **The legend says so.** "Levels are compared with your highest region in this week or the last
  4 weeks." ("the 2 logged weeks of the last 4", "the 1 logged week of the last 4" when fewer
  are logged). "Carrying the most": "Each level is compared with …". The heat map: "Levels are
  compared with your highest single day for any region in this week or the last 4 weeks." (week
  grid) or "… your highest region …" (4-weeks grid).
- **No full week yet.** "Levels are relative to your other regions this week." plus one line:
  "Colours compare your regions with each other until you have a full week logged."
- **What is printed for a region.** Simple: the level word only ("High"). Detailed: the share
  of the reference to the nearest 5% ("about 60%", "under 5%", "0%"), on the region list (the
  bar is the same share), the "All regions" controls, the heat map cells (the number, "60"; the
  cell's name reads "Quadriceps, Wednesday, high, about 60%"; *removed 2026-12-04 (medical-
  biomechanics review 4.2): cells print a level code, section 16.19*), "Biggest changes"
  (*removed 2026-12-04 (medical-biomechanics review 4.2)*), the region
  detail ("Region this week: About 60%"), the 28-day card (*removed 2026-12-04*; each bar, the average and the
  largest day), the session card's regions and the shared view. Under each: "Each percentage is
  a share of your highest region in this week or the last 4 weeks, rounded to the nearest 5."
  The drawn (no-WebGL) figure prints the share as a number on each shape in both views, so
  colour is never the only cue there.
- **Accessible names.** "Quadriceps: high, about 60%, medium confidence": the level in words
  first, then the share. A region with nothing: "Chest: no estimate yet, …".
- **Whole body.** *(Removed 2026-12-04 (medical-biomechanics review 2.2): no whole-body stat on
  Today, Body or the session card; the weekly total and the session load are that measure.)* Its share of the athlete's highest whole-body value of the same weeks
  ("About 50%", "Compared with your highest whole-body value in this week or the last 4
  weeks."). Before any earlier week exists: "–" and "It is compared with your earlier weeks once
  you have a full week logged."
- **Type of load / What built it** (region detail): *Type of load removed 2026-12-04
  (medical-biomechanics review 4.2), here and as "By load type" in the region's explain sheet.*
  Shares of that region's estimate, to the
  nearest 5% ("about 55%"), with "Shares of this region's estimate this week, rounded to the
  nearest 5." The AU figure beside each was removed.
- **Still exact AU:** session load, weekly total, daily totals, rolling averages, sport mix.
- **Plan comparison:** the region rows keep the sentence ("About 20% more than planned", "Not
  in the plan", "No exposure logged"); the two AU figures per region were removed.
- **Side split:** *(Removed 2026-12-04 (medical-biomechanics review 4.2).)* The unsplit part reads "About 20% of this region came from activities without
  a side estimate and is not split."
- **"How was this calculated?"** keeps the raw regional values, labelled "region units" ("Contributed
  190 region units (46% of this region)").

### 16.10 Accuracy, batch 2 part B: what was stated versus assumed, instead of a confidence word (2026-12-02)

Reason: `docs/research/app-data-audit.md` A5 and A6. The stored "confidence" is the parser
model's own rating multiplied by a fixed factor per knowledge-base entry; it can never read
"High" for a regional number and says little about accuracy. **Owner decision 2026-12-02**
(docs/PROGRESS.md, Decisions): on screens the indicator is now a statement of facts. Every
`confidence` and `source` field stays in the schemas and API responses (CLAUDE.md rule 3). This
section replaces the Low / Medium / High badge and the confidence dots of sections 1.1, 3, 4, 5,
6 and 16; ROADMAP AC2.4 still words it as "a confidence indicator" and was not edited.

- **A session** (Decode session, session detail, shared sessions): one line beside the source
  badge, from the stored session only. "Stated: duration, effort rating." ("Logged: …" when the
  session did not come from the athlete's own report); "Not given: effort rating."; "Assumed: 2
  details, listed with the activities." (the parser's own list, which each activity card still
  shows in full); "Not recognised: 1 of 3 activities." A line with no data behind it is left
  out.
- **An activity card:** the source badge and, when the parser assumed something, "Assumed: 1
  detail, below". No badge otherwise.
- **Session load:** "From the duration and effort rating logged" beside its source.
- **Region estimates** (region list, heat map, session card, region detail, whole body): once
  per group, "From expert-set weights · 3 of 4 activities matched". The count comes from the
  stored estimates (`sessions[].matched_activities` and `unmapped`); when a stored estimate
  cannot say, only "From expert-set weights" is shown.
- **A week:** the logging completeness with the weekly total (section 16.8).
- **The info control** is named "About <name>: how it is worked out, what it rests on and
  source"; its second entry is "What it rests on" (was "Confidence"): "The minutes and effort
  ratings you logged. It is as complete as your log." for session-RPE numbers, "Expert-set
  weights for the activities that were matched. An estimate, not a measurement." for regional
  ones, or the group's own statement.
- **Accessible names** of regions carry the level in words and the share, and no confidence
  word ("Quadriceps: high, about 60%").
- **"How was this calculated?"** has a "Technical detail" section: "Confidence value: Medium
  confidence" with "The parser's own rating of how it read your text, multiplied by a fixed
  factor for each matched activity. It does not measure how accurate the estimate is." The
  per-activity "Confidence: NN%" lines and the per-session words stay there too.
- **Also without a badge now:** the side split (it keeps "Expert estimate, not yet reviewed"),
  the Serves card, the tournament brief windows, the coach digest entries and the plan
  comparison (each keeps its source).
- **Unchanged:** Recovery and Insights. Their "confidence" is a sample-size ramp on measured
  values, a different quantity; it is left for a later decision.

### 16.11 Accuracy, batch 2 part C: a day not logged is not a rest day (2026-12-02)

Reason: `docs/research/app-data-audit.md` B2 and `docs/research/athlete-load-monitoring-evidence.md`
sections 10 and 11. Maths and fields: docs/LOAD_MODEL.md section 6.16. No total, comparison or
average changes; the look of 16.7 is unchanged. Tone: rest is neutral. No streaks, no
reminders, no "missed" days, no encouragement to log.

- **Four states.** Every day of a week view is one of: session logged, rest day, not logged,
  still to come (`days[].state`). In a shared view the API does not say which, and the earlier
  wording ("nothing logged") stays.
- **Day bars (Today, Detailed).** A logged day keeps its bar. A day without a bar shows a text
  mark instead of the dot: "Rest", "–" (not logged) or "·" (still to come), with the line "Rest
  = rest day. – = not logged. · = still to come." The image's name states each day in words:
  "Mon 5 Oct 360 AU, Tue 6 Oct rest day, Thu 8 Oct not logged, Fri 9 Oct still to come".
- **Day strip (Trends, Detailed).** The same marks where the AU number would be; each day
  button is named "Tue 6 Oct: rest day" / "not logged" / "still to come"; the caption reads
  "Daily totals in AU. Rest = rest day. – = not logged. · = still to come." The selected-day
  line reads "Tue 6 Oct: rest day." and offers "Log a session" except on a day still to come.
- **Marking.** Under the day bars and under the day strip, "Days without a session" lists the
  elapsed days that have no session: "Tue 6 Oct · Not logged" with "Mark as rest day", "Wed 7
  Oct · Rest day" with "Remove rest day" (each control is named with its day, "Mark as rest
  day: Tue 6 Oct"; 44 px targets). Under the list: "A rest day and a day not logged both add 0
  AU. Marking a rest day only says which one it was." On failure: "Couldn't save that. Please
  try again." Nothing is offered on a day still to come or a day with a session. The list is
  absent when every elapsed day has a session.
- **Completeness.** "3 of 7 days logged" is followed by the other states that are not zero: "·
  1 rest day · 2 days not logged · 1 day still to come". The progress bar counts logged plus
  rest days over the days elapsed and says the same sentence to assistive technology.
- **Instead of "count as 0".** With days not logged: "This week's numbers leave out anything
  done on the 2 days not logged." With none: nothing. "How was this calculated?" lists "3 of 7
  days logged, 1 rest day, 2 days not logged. A rest day and a day not logged both add 0."
- **Comparisons.** Where last week's total is shown or compared with: "Last week had 3 days
  not logged." Beside the 4-week comparison: "The 4 weeks before had 9 days not logged." Both
  only when the count is above 0 and the comparison is shown.
- **Rolling averages.** Above the two averages when their windows hold days not logged: "Not
  logged: 2 of the last 7 days and 9 of the last 28. These days count as 0 in the averages."

### 16.12 Accuracy, batch 2 part D: tennis counts beside the load (2026-12-02)

Reason: `docs/research/athlete-load-monitoring-evidence.md` (tennis section: serve volume and
match exposure are the tennis-specific measures with published reference values; no serve limit
exists). Fields: docs/LOAD_MODEL.md section 9.4. Shown on Trends in the Serves card (athletes
with the `serve_counts` capability; own view only). Plain counts: no level, colour band, limit
or target; nothing here is AU.

- **Serves** stay as they were: the stated count, labelled "Reported · A count from your log,
  not a load estimate.", compared with other weeks only once the week is complete.
- **"Match play this week"** (under the day strip of the card, only in a week with a match):
  "Counts from your log, not load estimates."
  - "Sets played": "5 sets", "Stated · from the scores of your matches"; when it applies, "1
    match without a score is not counted."
  - "Match time": "180 min", "Stated · from the duration of your match activities" (or "Not all
    stated: a duration was assumed or imported · from the duration of your match activities");
    when it applies, "1 match without a duration is not counted."
  - "Match serves, estimated" (only when a match has sets and no serve count): "about 120
    serves", "Estimate · Assumes about 40 serves per set for the 3 sets of matches with no serve
    count.", "It is not added to the serve count above. A serve count you give for a match
    replaces it."
  - For a completed week whose previous week was logged: "Last week: 2 sets, 50 min of match
    play." Nothing is compared while the week is in progress.

### 16.13 Body, Detailed: every muscle and tendon, with 3D zoom-ins (owner, 2026-12-03)

Owner request 2026-12-03: "Work on the difference between Detailed and Simple. I want Detailed
to be almost every muscle and tendon. And I want good visuals, 3D zoom-ins and animations."
Owner decision the same day: each muscle and tendon gets its own estimate. Maths and fields:
docs/LOAD_MODEL.md section 13 (`WeeklySummary.structures`, `.structure_reference`). The look is
16.7 (open layout, existing tokens); the level bands and the rounding are 16.9; what replaces a
confidence badge is 16.10. This section changes Body in Detailed only. Simple is unchanged, and
so is Today in both views (see "Left out").

Code: `components/load/AnatomyBody.tsx` (the Detailed body and its panel), `Anatomy3D.tsx` (the
canvas, loads `lib/body3d/anatomy3d.js` on demand), `lib/load/structureEstimates.ts` (values,
levels, wording, focus steps), `lib/load/structures.ts` (the generated catalogue of 114
structures), the model `public/models/anatomy.bin`.

- **The body.** In Detailed the region silhouette is replaced by the anatomy model: 114 muscles,
  tendons, fascia and ligaments on a skeleton, inside a faint skin outline. Each structure is
  coloured on the app's load scale (16.6) by `value / structure_reference`, where the reference
  is the athlete's highest single structure in the shown week or the logged weeks among the 4
  before it (never below the shown week's own largest, so no share passes 100%). A structure
  with any estimate is drawn at 4% of the scale or more, so it never looks like "nothing"; a
  structure with no estimate keeps the model's neutral colour. Tendons, fascia and ligaments are
  drawn paler than muscle.
- **Three steps of focus: whole body, one region, one structure.**
  - Whole body: the panel beside the body (under it on phones) is "Muscles and tendons" with
    **"Highest this week"**, the six structures with the largest estimates as rows.
  - A region: chosen from **"Zoom to a region"** (one chip per region under the body), from a
    row of "All 21 regions", or from a shape of the drawn figure. The camera flies to the region
    and everything else fades to a ghost (`focusRegion`); the panel lists that region's muscles
    and tendons, largest first. The URL is `/body?start=<week>&region=<id>` as before, and the
    existing region detail (level, share, 28 days, type of load, what built it) sits under the
    body instead of replacing the screen; while it is open its heading is the page title.
  - A structure: chosen from a row, or by tapping it on the body (a tap from the whole body
    puts its region in focus too). The camera flies in to it (`select`, to the tapped side) and
    the panel shows its detail card. The structure is not in the URL.
  - Back out one step at a time, structure, then region, then whole body: the control on the
    picture ("Whole body", or "Back to Shoulder" from a structure), Escape, or a tap on empty
    space. Choosing a region's chip again also returns to the whole body.
- **A row** is a real button, 56 px tall: the name, a small tag for a tendon, fascia or
  ligament, a bar, the level word with a dot in the level's colour, and the share to the nearest
  5% ("about 60%", "under 5%"). Never an AU figure. A structure without an estimate reads "No
  estimate". Accessible names: "Rectus femoris: high, about 60%", "Iliotibial band, fascia: low,
  under 5%", "Plantaris: no estimate this week".
- **The detail card** (the one quiet panel of the screen): kind and region ("Muscle ·
  Quadriceps"), the name, the level pill, the share of the reference ("About 60%") with the
  legend sentence, then: "Share of its region" ("About 35% of the quadriceps estimate", nearest
  5%); "How it's worked out" ("The quadriceps estimate for the week, split between the region's
  muscles and tendons using shares set in the knowledge base."); "What it rests on" (the week's
  region basis of 16.10, then "The split is an expert estimate that has not been reviewed by a
  sport scientist."); "Confidence value" ("Low confidence", with "The region's confidence value,
  lowered because the split adds a step that has not been validated. It does not measure how
  accurate the estimate is."); "Source" (the source badge). Without an estimate: "No estimate
  this week.", "Confidence not available", "Not available". For the five shapes Zamor drew:
  "This shape was drawn by Zamor; the source model does not include it."
- **The legend**, under the rows and on the card: "Each level and percentage compares a muscle or
  tendon with your highest muscle or tendon in this week or the last 4 weeks. Percentages are
  rounded to the nearest 5." ("the 2 logged weeks of the last 4" and so on; "this week's highest
  muscle or tendon" without an earlier week).
- **Always under the body:** "Each muscle and tendon is an estimate: its region's estimate,
  split using shares from the knowledge base. No validated method exists for this split and it
  has not been reviewed by a sport scientist. It is not a measurement of force." Red still means
  "most of this period's estimate", never anything else (16.6).
- **Controls with the 3D body:** Front / Back / Left / Right (the body opens at a three-quarter
  view; choosing the pressed side again turns it back after a drag), the Low to High scale, a
  **"Skin outline"** switch, and the hint "Drag to turn the body, pinch to zoom (a plain scroll moves the page, not the body). Tap a
  muscle to fly in to it. The colour shows each estimate on the scale above." On the picture: the
  way back (top left) and what the camera is on (bottom left: the name, the level word and the
  share). The canvas is a named image that takes the arrow keys, + and −, and Escape.
- **Motion.** Switching from Simple plays the opening reveal once (the skin dissolves to show
  the muscles); camera flights between the three steps; colours ease when the week changes; the
  selected structure pulses in mint; the card and the caption rise in; bars grow. Under
  `prefers-reduced-motion` the viewer is mounted with `reducedMotion` and nothing animates.
- **"All muscles and tendons":** the full list, one disclosure per region (closed at first, with
  the count), every structure a row, so each is reachable by keyboard and screen reader.
  Choosing one focuses its region and opens its card.
- **No estimates.** When the week has no `structures` (an empty week, an older backend), the
  model is still shown, uncoloured, with "No muscle estimates for this week yet."; every row
  reads "no estimate this week".
- **Load-type filter.** Structure estimates cover every type of load. While a filter is on:
  "The filter above applies to regions. Muscle and tendon estimates cover every type of load."
- **Fallback.** Same rules as the Simple body (16.5): without WebGL, with a software renderer,
  after a frame slower than 120 ms (remembered for the visit) or when the model cannot be
  loaded, the drawn front and back figures take the picture's place, with "The 3D muscles
  couldn't be shown here. Every muscle and tendon is listed below with the same estimates." The
  chips, the rows, the card and the steps back work the same (the way back is then in the
  panel), so the 3D picture is never the only way to a value, and colour is never the only cue.
- **"Log soreness or pain" mode:** a tap on a muscle, or a region chip, opens the soreness
  sheet for that region instead of zooming.
- **Layout.** Phones: view tabs, the stage (60% of the viewport height, 340 to 640 px), scale
  and switch, the region chips (one scrolling row), the panel, the notes, the full list, then
  the rest of Body. From `lg`: tabs, scale, switch, chips and notes on the left, the stage (730
  px, sticky) in the middle, the panel on the right, the full list under all three.
- **Credit**, small and muted wherever the model is shown: "3D anatomy: BodyParts3D, © The
  Database Center for Life Science, CC BY 4.0." (also `public/models/LICENSE.txt`).

Left out, and why:

- **Today keeps the region silhouette in Detailed.** Its body is a 230 x 430 tile beside
  "Carrying the most" whose tap opens Body; there is no room for the panel, and loading the
  model on the home screen would slow it. "Open body" leads to the Detailed body.
- **The selected structure is not in the URL**, so the browser's Back leaves the region, not the
  structure.
- **No per-structure change vs last week, side split or load-type split:** the API has none.

**No boxes, pills or dots (owner, 2026-12-03, after first seeing it).** The Detailed body follows
the open look of 16.7 without exception: the detail of one muscle is an open panel (no border,
fill or radius); regions under "Zoom to a region" are text links in two columns (one scrolling
line on phones), the chosen one underlined in peach; a level is its word beside a 2px tick in the
level's colour (`.app-level-tick`), never a pill or a dot; a share is a 2px straight bar
(`.app-structure-track`); "Skin outline" is a text switch that reads On or Off; the back control,
the caption and the hover label are plain text on the picture. Where the text above in this
section says chip, pill, dot or card, this paragraph wins. A zoom frames the muscle's own bounds
(`b` in the model header) so it fills the stage.

### 16.14 One background: no boxes, pills or circles anywhere in the app (owner, 2026-12-03)

The owner, on seeing the app: "there are still a lot of boxes for the buttons, I want it all to
blend in one background." This section wins over every earlier one (1 to 16.13) wherever they
give a control a fill, an outline, a pill or a circle. It is one block at the end of
`frontend/src/app/app.css`; no markup changed, so every accessible name, role and test hook is
as before.

- **Primary action** (`Button` primary, "Log a session", the phone +): peach text, left-aligned,
  with an arrow after the label; no fill. The white primary (Ask) is light text.
- **Secondary action:** light text with a thin underline that brightens on hover.
- **Options** (`Chip`, radio options, the 1 to 7 ratings, option labels): grey text; the chosen
  one is light, medium weight, with a 2px peach line under it. Colour is not the only cue: the
  weight and the line change too, and `aria-pressed` / `aria-checked` are unchanged.
- **Switches:** the words On and Off; the track and thumb are not drawn.
- **Mic and +:** the glyph alone in peach; no circle and no pulsing ring.
- **Level marks:** a 2px by 12px tick in the level's colour instead of a dot, always beside the
  level word.
- **Notices and option rows in a page:** no panel; a hairline under them.
- **Phone tab bar:** the icons on the canvas, no blurred pill; the page fade behind it stays. The
  current tab has a short peach line instead of a dot.
- **Still a surface, on purpose:** dialogs, sheets and menus (they must cover what is under
  them), text fields' single underline, and the cells of the heat map (a grid of values).
- Targets stay 44px high. Focus rings are unchanged.

### 16.15 Content review for potential customers (owner, 2026-12-03)

The owner: "review all of the informations on all of the pages and make it the best for potential
customers. It needs to be very precise and useful, but a lot of important informations, not just
informations." Where this section differs from earlier ones (7, 8, 16.8 to 16.13), it wins. Rules
applied on every page: the reader's first question is answered first; a number never stands alone
(unit, period, what it is built from, what it is compared with); one term per thing; limits stated
once where they matter; first-use states say what will appear, how to get it and how long it
takes; nothing invented.

- **Landing page.** H1 "One record of your training, for you and the people you choose." (the old
  line claimed an effect on the body that the app does not measure). Order: hero, definition, how
  it works, formula, what it covers, what Zamor does not do, privacy, sports, feature list,
  screens, Simple/Detailed, who it is for, feature cards, questions, early access. The
  body-region estimate is described as a second number on its own scale that does not add up to
  the session load. Eleven questions. Waitlist entries are deleted after 180 days (as in the code
  and `legal/privacy.md`). Still names no device (decision of 2026-10-28).
- **Today and the weekly total (also Trends).** Under the number: "From 2 of 3 sessions on 2
  days. 2 days not logged, 3 days still to come." and, while the week is in progress, "Your
  average of the last 4 weeks: about 1,340 AU a week." as context (not a percentage; open
  decision against 16.8). The "N of 7 days logged" row is not shown in the athlete's own view.
  First use: "Nothing logged yet. …". Simple also says "Built from 2 of 4 activities. 2 are not
  included yet." The stale notice sits below the body on Today and explains the rule set and
  that nothing entered is changed.
- **Levels.** The zero level reads "None", not "Rest"; "Rest" is only the rest-day mark (16.11).
- **Body, Detailed.** "Highest this week" rows name their region, with the caption "The 6 largest
  estimates of 114 muscles and tendons, each with its region." and a note that a region with few
  listed structures gives each a larger part (LOAD_MODEL 13.9).
- **Trends.** The heat map text says what rows, columns, the percentage and 0 mean. "Still
  settling: 12 of 28 days of data so far. …".
- **Session review.** "What Zamor understood from your words"; "Assumed by Zamor, not stated by
  you" (replacing "Here is what we understood" and "Assumptions the parser made" in sections 7
  and 16.10); "Not recognised yet" says what it does and does not affect.
- **Ask Zamor.** States its scope (12 weeks of totals, check-ins and matches; 28 days of
  sessions), that it gives no training or medical advice, and "19 of 20 questions left today".
- **Your data.** The export and deletion lists name everything included, deleted and kept; the
  PDF is described as a summary, not the complete record.
- **Sharing.** "Sharing since <date>" on each active card; each category says exactly what is
  shown; a coach's empty screens explain that sharing starts with the athlete.
- **Shell.** The email notice says what confirming allows: "Confirm your email to share, accept an
  invitation, link a guardian or connect an app. Logging and your own numbers work without it."

### 16.16 Short screens and one Science page (owner, 2026-12-03)

The owner, on seeing 16.15: "too much information written and added in small text. Take that off
and add a page called something like scientific info and work. Make the rest like the websites
and apps of big companies." This section wins over 16.15 and every earlier section wherever they
put an explanatory sentence on a screen.

- **Screens carry no method text.** A headline, the key number or picture, short labels (mono,
  for example "3 of 4 sessions · 3 days not logged · 3 days still to come"), at most one short
  line per block, and a quiet "How Zamor works" link. The stale notice is "Estimates use an older
  rule set." plus Recompute. Info sheets are one or two sentences plus the link.
- **`/science` ("Science", link label "How Zamor works")** is the one place for the method, the
  evidence and the limits. Public, outside every route group. Sections: `session-load`,
  `body-regions`, `muscles-tendons`, `levels`, `trends`, `limits`, `sources`. Linked from the
  site header and footer, the profile menu, the You screen, info sheets and the Detailed body.
- **Landing page:** about 800 words (from about 1,800); six questions; the feature list and the
  principle quote are dropped; long explanations are links to `/science`.
- **Still on screen, tightened:** the Ask Zamor consent text, what is deleted before deleting a
  session or account, what each sharing category shows when chosen, guardian rules at the point
  of use, error messages, "Est." marks, the BodyParts3D credit, accessible names.
- The corrections of 16.15 stand: no claim it removed as untrue has returned.

### 16.18 Simple / Detailed first under the title (owner, 2026-12-04)

The owner: the Simple / Detailed toggle must be the first control under the page title on Today,
Body and Trends, above the week selector and the body.

- **`ScreenHead`** (`components/ui/ScreenHead.tsx`, `data-testid="screen-head"`): the `h1` (with
  its eyebrow and right-hand text) and the `ViewToggle`, and nothing between them. On phones the
  toggle sits directly under the title; from `lg` it is in the title row, on the right.
- **Today:** date eyebrow, title, toggle, then the week's body and numbers.
- **Body:** title, toggle, then the week selector (`controls`), the filter chips (Detailed) and the
  body. With a region open the region's own heading is the title and the head is not shown.
- **Trends:** title, toggle, then one row with the week selector and the Week / 4 weeks control.
- Tests: each screen's test checks the order (title, toggle, then the week selector or the
  panel) and that title and toggle share the head; `e2e/smoke.spec.ts` checks the toggle is in
  the head on Body.

### 16.19 Medical-biomechanics review, steps 1 and 2: labels and display only (2026-12-04)

From `docs/research/medical-biomechanics-review.md` section 7. Nothing stored or computed
changed. The displays it removed are marked "Removed 2026-12-04" where earlier sections describe
them (the Type of load card and the "By load type" line of the region explain sheet, Biggest
changes, the numbers in heat-map cells, the region percentage changes, the surface note, the
dominant-side split and the clay and dominant-side lines of the explain sheet, the whole-body stat,
the 28-day region chart).

- **One effort scale, 0 to 10, with anchors** (`lib/session/effort.ts`): 0 Rest, 1 Very, very
  easy, 2 Easy, 3 Moderate, 4 Somewhat hard, 5 Hard, 7 Very hard, 10 Maximal (6, 8 and 9
  unlabelled). The same anchors on every effort control: the chips on each activity of the
  review, the RPE number fields and the imported-workout rating. Each anchored chip is named
  "7 Very hard" and the anchors are one line under the chips, read with the group. With nothing
  chosen the keyboard stop is 5, not 0, so Tab then Space never records a zero-load activity by
  accident (`RatingGroup` `unselectedFocus`); nothing is selected until the athlete chooses.
- **Check-in end labels:** each 1 to 7 rating names its ends beside the label ("1 very poor ·
  7 very good" for sleep, "1 none · 7 extreme" for the others), and a saved check-in reads as a
  labelled summary ("Sleep quality 5 of 7, …"), so no number stands alone.
- **Value axis on the daily bars** (`WeekBars` on Today, `WeekStrip` on Trends): round ticks from
  0 in AU beside the bars, a faint line at each, the bars drawn against the axis top. A small day
  is drawn true to the axis with a fixed 2px floor (the earlier 6% minimum overstated it).
- **"%" on the flat map:** the drawn (no-WebGL) figure prints each region's share with its "%"
  ("60%", "<5%"), so the number reads as a share and colour is never the only cue.
- **Heat-map level codes:** no number in a cell; each cell prints a short code, N (none),
  L, M, H, VH, in the swatch's text colour and hidden from assistive tech (the cell's name is
  "Shoulder, Tuesday, high"). The key under the grid pairs each code with its word. Neighbouring
  shades differ by only about 1.5 to 2:1, so the code carries the level, not the shade.
- **One hue for load everywhere:** the warm sand ramp of `app.css` (dark canvas). `globals.css`
  (outside the app theme, and its dark-scheme override) used a blue ramp until 2026-12-04; it now
  uses the same sand hue, darker steps on the light surface, each step 1.5:1 or more and text at
  4.5:1 or more on every swatch (`lib/load/loadScale.test.ts`). The landing page keeps its own
  neutral grey ramp (`site.css`).
- **Recovery and Patterns:** "The middle half of your last 28 days" for the range; "From N days"
  (not nights: resting heart rate and Apple's SDNN are daily values) in place of a confidence
  badge (Recovery superseded the same day by 16.20: the range is the 10th to 90th percentile,
  named "The range most of your last 28 days fell in", and the count reads "From N nights"); on Patterns the count is in the engine's sentence ("Across 12 weeks in your log, …"), so
  no separate "Based on N weeks" line; no confidence badge on Insights.
- **Kept or restored copy:** the tournament brief opens with "Facts from your own log. Nothing
  here is advice."; the equipment note keeps its assumption ("Hours are all the tennis you logged
  since each item's date, not time with that item."); the dominant-hand note on /you no longer
  promises a split ("Saved with your profile; used to read your sessions (expert estimate, not yet
  reviewed).").

### 16.20 Engine 0.8.0 on screen: muscles and sites, the pain log, own records (2026-12-04)

The screens for the medical-biomechanics review's steps 3 to 7 (engine 0.8.0, health-log rules
H1 to H4, session and profile fields). It supersedes parts of 16.13 (per-structure values), 16.9
(what the body paints) and section 8 (the soreness sheet); those are marked below.

**Body: two layers.**
- *Muscles.* The body on Body, Today, the Trends heat map, the session card and the shared load
  view paints `muscle_view` only: the muscular part of the region estimate, on its own reference
  (`lib/load/muscleView.ts` adapts it to the existing figure, lists and heat map). Same one-hue
  scale, same level words. The eyebrow is "Muscle groups, estimated" and one caption sits under
  the figure: "Which muscle groups your logged activities involved, estimated from expert-set
  weights. Not a measurement." The **load-type filter is removed** (`LoadTypeFilter` deleted):
  there is one kind of estimate on the body, so there is nothing to filter.
- *Detailed 3D body* (supersedes 16.13's per-structure numbers): every muscle carries its muscle
  group's shade. The panel lists the six highest groups; a group in focus shows its level and
  share once, then its muscles by name only. A muscle's card says "Shaded as its muscle group:
  <group>". Tendons, fascia and ligaments are named and never shaded ("Not shaded"). No bar,
  share or number belongs to a single structure anywhere.
- *Region detail on Body:* "What built it" lists the activities and their sessions with no
  percentage and no bar (the API's percentages are shares of the all-types total, not of the
  muscular estimate shown).
- *Joints, tendons and bone* (Detailed, under the muscle list; `SitesList`): the engine's named
  sites as a plain two-column list of count facts, each with its unit, where it comes from ("you
  stated", "from your log", "estimated", with "about" before an estimated number) and last week's
  value. No colour, no level, no bar, no share. Hidden when the API sends none (shared views).
- *Under 18:* Detailed shows the drawn region figure, not the 3D muscle model, with one line
  saying so; the sites list is still shown.
- *Left and right in words:* when the playing hand and the backhand are both known (tennis),
  one sentence in Detailed: "Serving and forehands are on your right arm. Your two-handed
  backhand also uses your left wrist. Serving works the left side of your abdomen more than the
  right." No percentage and no comparison of the two sides.

**Pain log** (supersedes the tap-the-body log mode of section 8).
- "Log soreness or pain" opens the sheet directly; the body is never tapped to log, and pain is
  never drawn on the muscle estimate (no markers on regions, no guidance in a region detail).
- The sheet: "Where?" (the API's 18 areas), "Which side?", "What is it?" (soreness or pain),
  "How much?" 0 to 10 with "0 = none · 10 = worst imaginable", "Did it change your training?",
  "Anything else?" (the six ticks), date, note. Every option label is the API's
  (`GET /soreness/areas`). No field asks for a cause or a condition name.
- Guidance is per area and side. The box shows the server's sentence verbatim and, under "Shown
  because:", the server's reason sentences verbatim (`reason_details[].text`). The client writes
  no guidance or reason wording of its own.
- The head area shows the server's head note at once; the standing note about symptoms during
  exertion is a disclosure at the foot of the sheet. Both come from `GET /safety-info`, verbatim.
- Lists (Body, You, shared view) name the area with its side and show the training answer and
  ticks in the API's labels; two columns on wide screens.

**Check-in.** An optional "Hours slept" field (0 to 16, half hours). The collapsed card and You
show the API's comparison labels (above, about or below your usual), or "Not enough days yet to
compare with your usual (N of 14 days logged)", and the 7-day and 28-day mean hours slept. The
check-in table on You gains a "Slept" column once any day has hours.

**Illness notes** (Recovery, own view only). "Illness notes" section with "Only you can see
these.", "Add an illness note" (a sheet with the API's options), the last 28 days listed, and a
mark on the Recovery timelines for each noted day with a line in words ("Illness note on 2 days:
5 Oct, 6 Oct"). The server's guidance for the notes is rendered verbatim.

**Recovery: 7-day average against the athlete's own range** (impl spec E6; replaces the
Recovery line of 16.19). Each card, top to bottom:
- Pills: "Measured", the source app ("From WHOOP · also from Garmin"), "From 14 nights" (the
  API's `n`, the values the range rests on; shown only when there is a range) and, when the API
  marks the metric `precision: "lower"` (HRV recorded as SDNN), "Less precise; trend only".
  The count word is the API's `count_unit`: nights, or days for SDNN ("From 3 days").
- Headline: the 7-day average (`week_mean`) in the large number, beside it "7-day average ·
  from 6 nights" (`week_n`). With fewer than 3 values in the last 7 days there is no number:
  "Not enough nights this week (2 of 3)" stands in its place ("Not enough days this week" for
  SDNN).
- "Latest: 52 bpm · Sun, 11 Oct 2026": the most recent single value, muted, context only.
- The engine's sentence, verbatim.
- "The range most of your last 28 days fell in: 50 to 53 bpm" (the API's `range_label`,
  capitalised; `usual_low` / `usual_high`, now the 10th to 90th percentile). Never "your usual
  range" and no longer "the middle half". Shown whenever the API sends a range, also in a week
  with too few nights. With an average but no range: "Not enough data yet (3 of 7 values)".
- The 28-day line: the range is a muted band drawn from the unrounded bounds, only over the
  days it was computed from (it stops at `baseline_end`, 7 days before today), so the 7 days
  being averaged sit to the right of it. Values listed as text as before.
- Intro line: "7-day averages of measured values, compared with your own last 28 days."
- Unchanged: neutral palette, no colour or word for good or bad, sleep to the nearest 15
  minutes everywhere on the card, the two-HRV note, illness marks.

**Serves card.** The sets-based serve estimate prints its per-set assumption once: the API's
`serves_estimate_note`, with "Estimate · from the 3 sets of matches with no serve count" above
it. The card's own "Assumes about 40 serves per set for the 3 sets…" sentence is used only when
the API sends no note. "Games played" joins sets and match time under "Match play this week"
once the athlete has entered games on a match: "41 games", "Stated · as entered on your
matches", "Last week: 18 games" (completed weeks only, and only when the API has a value for
last week), and "2 matches without games entered" when some matches have none. A plain count:
no level, no target.

**Records** (`/records`, every athlete including under 18). "Health problems" (what the athlete
noticed, dates, area; never a cause) and "Measurements" (taken by a professional, left and right
side by side as the athlete's own trend; no thresholds, no colour). Both are private to the
athlete. The "Your record" link on You is shown to minors too; teams stay adults-only.

**Insights.** A card states which measure it used (`association-measure` line) and, when the
weeks are too few, "Not enough to tell yet (N of 12 weeks)".

**Week in counts** (Detailed, Today and Trends; `WeekBreakdown`): "Hard days" (days with a
session rated 7 or more) and "Rest days" (days marked as rest) as two counts; "By session type"
(court, match, gym, conditioning, other; AU, minutes and sessions, with a neutral length bar,
never the load scale); "Strength this week" (volume load, sets and hard sets with last week
beside each; per lift: sets, reps, heaviest, volume load, hard sets, and last week's line; two
columns on wide screens; "As you logged it. Volume load is sets × reps × kg; it is not part of
the load in AU."). All hidden when the API sends none. "Still settling" now uses the engine's
`ewma_days_fed` of `ewma_settling_days`.

**Session detail.** Under the load card, a short list ("Timing and conditions", omitted when
empty): the heat tag in plain words from the stored bands ("Hot · humid · outdoors"; no
multiplier, no advice), "18 h after your previous session", and "Average heart rate: 78% of your
entered maximum" (a description; no zone). The session block shows the start time and, when the
rating was given late, "7 · Rated 30 hours after". A section "How hard was it on…" holds three
optional 0 to 10 rows (Legs, Upper body, Breathing) with "For your own record; not used in any
number."; one tap saves, each can be cleared. A non-strength activity has an optional "Distance
(km)" (shown as "5.2 km"). The review before saving offers start time, distance and the match
details too.

**Match.** Optional "Format" (best of 3, best of 5, pro set, tiebreak sets, other), "Games
played" and "Singles or doubles"; the summary line carries them ("Best of 3 · Doubles · 23
games"). The serves card prints the API's `serves_estimate_note` as sent.

**You.** "Backhand" (one-handed, two-handed, not said; tennis) and "Maximum heart rate" (100 to
230, optional, clearable: "Entered by you. Used only to describe a session's average heart
rate.").

**Science page.** Section 03 is now "Muscle groups on the body" (group shading only and why;
the serve's published activation order with its source), with two new sections: 04 "Joints,
tendons and bone" (`#joints-tendons-bone`, counts) and 05 "Pain log and check-in" (`#pain-log`,
the rules written out with the backend's thresholds). Levels, Trends, Limits and Sources are 06
to 09. Kovacs and Ellenbecker 2011 is added to the sources.
