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
6. No **Coach** tab (Phase 6). Sharing and export shipped in Phases 5 and 6, so the public site
   may describe them in approved wording only: sharing is by category, the athlete chooses it,
   can stop it at any time and is never required to share (under 18s: a parent or guardian
   approves each coach or physio); export is JSON or CSV files plus a PDF summary. AI tips, "remembers next
   time" claims and video stay out. Owner decision 2026-10-28: Zamor connects to no devices, so
   the public site names no imports, wearables, Apple Health, WHOOP, Garmin or Health Connect.
   Owner decision 2026-10-28 (positioning): the public site leads with team coordination around
   the athlete; it never says or implies that everyone sees everything ("full visibility", "see
   all", "nothing hidden"), never implies that joining a team shares data, and labels every
   Phase 7b/7c feature (teams and organizations, athletic trainer / nutritionist / sport
   psychologist roles, staff notes, restriction summaries, staff-logged sessions, duplicate
   merging, load from everyone's entries, the memory timeline, set-by-set lifts, the health
   record, team spaces, AI drafts for staff) "Coming in early access". Owner direction
   2026-10-28 (later the same day): the public site shows **no load figures** at all (no
   numbers, "AU", "Estimated"/"est.", session-RPE maths, confidence or source lines); load is
   one short mention without figures. Rule 1 above applies to the app screens, not the public
   site.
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

## 8. Public website: landing page (`/`), auth and legal pages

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

**Messaging** (owner, 2026-10-28): team coordination around the athlete and organisation over
load. One shared record for the athlete and the people who support them; each person adds what
they know and sees only what the athlete shares with them. Anyone who supports an athlete can
create their own account (one signup for everyone). The AI organises and drafts; people decide.
**No load figures on the public site** (owner direction 2026-10-28): no numbers, "AU",
"Estimated"/"est.", session-RPE maths, confidence or source lines; training load is one short
mention without figures, last among the live features. Truthful availability: what exists today
is stated plainly; anything not built yet sits inside an element with `data-coming="true"` that
shows the visible label **Coming in early access** (`ComingBlock` / `ComingTag`,
`frontend/src/components/landing/Coming.tsx`: dashed outline, outlined dot and the words, never
colour alone). `LandingPage.test.tsx` checks every coming feature against it and asserts the
absence of load figures.

**Landing sections in order** (all strings in `frontend/src/components/landing/copy.ts`):

1. Glass pill nav over the hero photo: wordmark (Z mark + "Zamor"), links The team / How it
   works / AI / Privacy (from `lg`), **Log in**, **Get early access**. No load link.
2. Hero (full-bleed photo): eyebrow "Early access · every sport, tennis first"; H1 "Your whole
   team, on the same **page.**"; "The athlete and the people who support them, working from one
   shared record. The athlete decides who sees what, person by person."; the sports line;
   **Get early access** and **How it works**; the line "Coach, physio or parent? Create an
   account to support your athletes." linking to `/signup`. Beside it (below it on mobile) the
   animated example card "Example · Shared record" with three entries by role (no names, no
   figures): Athlete · Logged tennis practice (the sentence "Tennis practice, 90 minutes, pretty
   hard." with its recognised parts highlighted, "Reviewed and saved by the athlete"); Coach ·
   Proposed Thursday's session ("Footwork and movement, 60 min", a fixed `ProposalTitle`,
   accepted by the athlete); Physio · Shared a restriction summary ("No serving until Friday."
   The clinical note stays with the physio.) labelled Coming in early access.
3. Ticker "Example entries": live coordination examples by role, no numbers ("Athlete · logged
   tennis practice", "Coach · proposed a footwork session · accepted", "Parent · approved a
   coach", "Athlete · stopped sharing check-ins", …). Pause control and reduced-motion rules
   unchanged.
4. 01 / The idea — one paragraph (one shared record; each person adds what they know and sees
   only what the athlete chooses to share), second half muted.
5. 02 / The team (`#team`) — "Everyone who supports the **athlete.**": roles today (athlete,
   coach, S&C coach, physio, parent or guardian for under-18s) and, in one coming block, the line
   "These roles, and teams, are for athletes 18 and over.", athletic trainer, nutritionist, sport
   psychologist and a "Teams and organizations" card (joining a team shares nothing on its own;
   for athletes 18 and over).
6. 03 / Accounts for everyone (`#accounts`, privacy-band colour) — "For coaches, physios and
   **parents.**": anyone who supports an athlete can create their own account; one signup works
   for everyone; a coach sees only what each athlete shares. Live cards: coaches and S&C coaches
   (see shared categories, send plan proposals, weekly overview), physios (see shared
   categories), parents and guardians (approve each coach or physio for an athlete under 18).
   Coming block: team spaces and inviting a whole squad; nutritionist, sport psychologist and
   athletic trainer roles; staff logging sessions with the athlete asked for their own RPE.
   **Create an account** links to `/signup`.
7. 04 / How it works (`#how-it-works`) — clay-court photo with a glass "Example · The athlete's
   log" panel (Sport Tennis, Duration 90 min, Effort Hard, "Reviewed by the athlete before
   saving"; no load figure) and six steps: The athlete logs; The coach plans; The physio shares a
   summary (coming); Each person stays current (weekly overview for coaches); Staff log sessions
   too (coming; entries merge and count once); Shared notes from staff (coming).
8. 05 / The AI (`#ai`, evergreen band) — "The AI organises. People **decide.**". Live: from words
   to a log (review and correct before saving); a weekly summary in words that cites the
   sessions it used; Ask Zamor (cites sources, opt-in). Coming block: drafts for staff (notes and
   follow-up tasks a person approves before anything is saved); answers from the whole record
   (each person's view limited to what the athlete shares). Principles: "The AI organises and
   drafts; people decide." "Nothing it drafts is saved without a person approving it." "It is
   not a doctor and gives no medical advice." No accuracy figures, "smart coach", prediction or
   personalised plans.
9. 06 / Privacy (`#privacy`) — "It works because the athlete **decides.**", private by default,
   and six rows: Per person, per category (choose, stop sharing at any time, Zamor never requires
   it); A parent or guardian approves (under 18); Joining is not sharing (coming); Clinical notes
   stay clinical (coming: never shown to coaches, restriction summaries only to people the
   athlete shares them with, psych notes only author and athlete, 18 and over); Export or
   delete; It's not a doctor.
10. 07 / The athlete's memory (`#memory`, all coming) — "Everything in one **timeline.**", the
    set-by-set lifts and own health record (18 and over) cards, and a photo tile with a labelled
    example of timeline entries (kinds and who added them, no numbers).
11. 08 / Available today (`#product`) — dark band, "What you can use **today.**", horizontal
    rail of eight photo cards, all live, organisation first and load last (coaches/physios/
    guardians, coach plans, weekly overview for coaches, plain-language logging, check-ins and
    soreness, Ask Zamor, tennis in depth, training load: "Training load per body region, with how
    each figure was calculated, and weekly trends.") with Previous / Next buttons
    (`aria-controls`; at either end `aria-disabled` and a no-op, never `disabled`, so keyboard
    focus stays) and a focusable scroll region (`role="region"`, "Zamor features").
12. 09 / Every sport — full-bleed photo band, "Built for every **sport.**", the sports list.
13. 10 / Early access (`#early-access`) on the evergreen band — "Want to try it early?", the
    form (email, **I'm 13 or older**, **Join**) in a glass panel, the small print and the
    optional removal sentence. Behaviour unchanged: `source: "instagram"` for `?src=instagram`,
    else `"landing"`; nothing else is sent. Pre-launch checklist as before (privacy notice,
    contact address, neutral age question, double opt-in).
14. Footer on the same band: wordmark, "The athlete's training record, shared on their terms.
    Not medical advice.", How it works / AI / Privacy, Privacy notice / Terms of use / Instagram
    (when configured), © 2026 Zamor.

Removed in the repositioning: the "Simple or detailed." section (the app's Simple / Detailed
toggle is unchanged) and the "What it does" load bento (body map, decode, heatmap, region list
and region detail phone visuals).

After an account deletion (`/?account=deleted`) the neutral notice sits above the hero text on
a solid cream card with ink text, so it reads over the photo.

**Auth and legal pages** (`frontend/src/components/site/PublicShell.tsx`): same cream, Geist and
wordmark (linking home); page titles in the light display style. Auth pages put the hero photo
and line beside the form from `lg`; legal pages are one reading column. Forms, validation,
flows and routes are unchanged.

**Zamor overrides of the VITAL reference** (these win over the reference and its DESIGN.md):

- The brand is Zamor; the word "VITAL" never appears.
- Only what Zamor does today, plus Phase 7b/7c features under the visible "Coming in early
  access" label. Left out on purpose: food/photo meal logging, body or camera
  scans, Mind/breathing, clubs/social/community, device HRV claims, "no streaks" claims, avatar
  testimonials and named sample users. No imports or devices at all (owner decision
  2026-10-28): no Apple Health, WHOOP, Garmin, Health Connect or wearables, no heart rate or
  sleep from devices.
- Photos: adults or no people only; no photo of a possible minor next to body-load copy.
- No load figures on the public site (owner direction 2026-10-28; replaces the earlier rule that
  every load number on the site shows "Estimated"/"est." and AU with confidence and source, which
  still applies inside the app, section 1.1). Examples are labelled "Example" / "Example entries".
- Peach and mint never encode a level; peach is only the live dot, the ticker separators, the
  wordmark bar and transcript highlights.
- No external requests at runtime (fonts and photos are same-origin; `public/img/` is excluded
  from the proxy like `public/icons/`).
- WCAG AA text contrast, 44px targets, visible focus (ink on cream, peach on dark), works at
  375px with 16px gutters and at 1280–1440px without horizontal scroll.

The landing page no longer renders the example-week phone visuals (no load figures on the public
site). The dataset in `frontend/src/lib/demo/` and its tests are kept for previews.

## 9. Example week dataset (Storybook-style previews; no longer shown on the landing page)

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
- **Trends: Serves card.** Below "Biggest changes" in both Simple and Detailed: "Reported · A
  count you reported, not an estimate.", the total in large type ("80 serves", a count, never AU),
  confidence and source, neutral comparisons ("+15% vs last week", "About the same as your average
  of the last 4 weeks") and a 7-day strip with the number printed under every bar. Never compared
  with a "safe" number.
- **Region detail: side split.** For shoulder, elbow and forearm/wrist only, a "Dominant and
  non-dominant side" card between the delta lines and "Last 28 days": "About 75% of this
  estimated tennis load was on your dominant (right) side" (rounded to 5%), the confidence badge
  and a dashed "Expert estimate, not yet reviewed" badge, plus the unsplit part when some
  exposure has no side estimate. Without a dominant hand the card holds one link, "Set your
  dominant hand on You to see the split". A descriptor only: never "imbalance", never good or bad.
- **Explain sheet.** A tennis activity on a surface gets "Clay: impact x0.9, expert estimate, not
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
  engine sentence verbatim, usual range or "Not enough data yet", "Measured" / "Association" labels
  with source and confidence; sparklines are hidden from screen readers with a text summary.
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
