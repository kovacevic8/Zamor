# VITAL — App Design Spec

The single source of truth for how the VITAL app looks, moves and reads.
Pixel references for every screen are in `/reference` (open them in a browser). Tokens are in `/tokens`. Photos are in `/assets/images`.

**When this document and a reference file disagree, the reference file wins on visuals; this document wins on behavior and rules.**

---

## 1. Design direction in one paragraph

Dark "spatial glass". A near-black evergreen canvas (`#0A110E`) lit from behind by a heavily blurred, slowly drifting copy of the screen's own photograph, so every screen has its own ambient color. Content sits on frosted-glass tiles with hairline light borders. Numbers are large and thin (Geist 300, tight tracking) with small monospace units and labels. Only two accents exist: **peach `#FF9F6E`** (effort, load, peaks, recording/live) and **mint `#8FE3B9`** (time, recovery, positive trends, synced). Real photography carries emotion; data carries everything else. Motion is calm and physical: things rise out of a slight blur, rings draw, bars grow, the mic breathes.

## 2. Non-negotiable rules

1. **Background is never flat.** Every screen has `.vt-ambient` (its hero photo blurred 90px, opacity .38–.55, drifting 26s) under `.vt-vignette`.
2. **Two accents only.** Peach and mint. Never introduce blue, purple, red or gradients between hues. Neutral data uses `#F2EFE9`.
3. **Glass is for containers, not text.** Tiles, nav, chips and panels use `.vt-glass`. Text is always on a solid or sufficiently dark area.
4. **Numbers are the hero.** Metric values use `.vt-num` (weight 300) at 24–64px. Units are always `.vt-unit` (mono, 11px, muted). Never bold a metric.
5. **Labels are mono, uppercase, spaced.** `.vt-label`, 10.5px, `letter-spacing: .12em`. Never write sentence-case labels above metrics.
6. **One value, stated plainly.** Show a single confident value. No “estimated”, “measured”, “calculated”, “±”, ranges, “pending”, “review required”, confidence scores or source badges in the UI. (Accuracy and provenance live in the backend only.)
7. **Factual copy.** Headlines state facts (“Weekly load 1,910 AU, up 18%.”), never marketing (“Your strongest week ever!”). No exclamation marks, no emoji.
8. **Light surfaces are rare and intentional:** the active nav tab, the primary button, the Ask VITAL dock and the “Load” stat card are `#F2EFE9` with `#0A110E` text. Everything else is dark.
9. **Every interactive element is ≥ 44 px** and is a real `<button>` / `<a>` / `<input>`.
10. **Respect `prefers-reduced-motion`.** All animation off, layout identical.

## 3. Tokens (summary — full list in `tokens/tokens.css`)

### Color
| Token | Value | Use |
|---|---|---|
| `--vt-bg` | `#0A110E` | App canvas |
| `--vt-text` | `#F2EFE9` | Primary text, light surfaces |
| `--vt-text-muted` | `rgba(242,239,233,.64)` | Secondary text |
| `--vt-text-label` | `rgba(242,239,233,.60)` | Mono labels |
| `--vt-glass-bg` | `rgba(255,255,255,.06)` | Tile fill |
| `--vt-glass-border` | `rgba(255,255,255,.10)` → hover `.22` | Tile border |
| `--vt-divider` | `rgba(255,255,255,.08)` | Lines inside tiles |
| `--vt-track` | `rgba(255,255,255,.07)` | Empty ring/bar track |
| `--vt-warm` | `#FF9F6E` | Peach accent |
| `--vt-cool` | `#8FE3B9` | Mint accent |
| `--vt-warm-text` / `--vt-cool-text` | `#FFC4A3` / `#BFF2D6` | Highlighted words in transcripts |

Accent tints for stat cards: background `rgba(accent, .08)`, border `rgba(accent, .25–.28)`, label in the accent color.

### Typography — Geist + Geist Mono
| Role | Spec |
|---|---|
| Display (page title) | 60px / .92, weight 300, tracking −.055em; one key word in weight 500 (“Good afternoon, **Maya**”). Mobile: 20–30px. |
| Metric XL | 64px, 300 (hero number in a chart tile) |
| Metric L | 44px, 300 (metric strip) |
| Metric M | 28–40px, 300 (stat cards, scan result) |
| Metric S | 22–26px, 300 (legends, meal cards) |
| Card title | 26–36px, 300 with 500 emphasis, tracking −.035em |
| Body | 14–15px / 1.5, 400, muted |
| Item title | 14–15px, 500 |
| Label | Geist Mono 10.5px, uppercase, .12em, 60% white |
| Unit | Geist Mono 11px, .04em, 58% white, 5px left margin |
| Transcript | 36px desktop / 30px mobile, weight 300, line-height 1.35 |

Use `font-variant-numeric: tabular-nums` on changing numbers.

### Shape, space, depth
- Radius: tile 30 (mobile 26), nested card 20, thumbnail 12, pills 999.
- Desktop: max width 1320, side gutter 32, grid gap 14, 12-column bento.
- Mobile: 390×844 frame, side padding 18–20, gap 12.
- Glass: `blur(28px) saturate(150%)`, inner top highlight `inset 0 1px 0 rgba(255,255,255,.08)`, drop `0 24px 60px rgba(0,0,0,.28)`.
- Glow (accent elements only): rings and chart lines use an SVG `feGaussianBlur` stdDeviation 3 merged under the stroke; peak bars get `box-shadow: 0 0 24–30px rgba(255,159,110,.35–.4)`.

## 4. Motion

Default easing `cubic-bezier(.2,.7,.2,1)`. Panels/sheets `cubic-bezier(.2,.8,.2,1)`.

| Moment | Spec |
|---|---|
| Screen enter | Each block: opacity 0→1, translateY 18→0, blur 6→0 px, .9s, stagger 60 ms top-to-bottom |
| Ambient photo | translate (−3%, 2%) + scale 1→1.08, 26s, alternate, infinite |
| Hero photo inside a tile | scale 1.12→1, 2.6s on enter |
| Activity rings | stroke-dashoffset from full circumference to value, 1.8s, start .5s, rings staggered .15s |
| Sparklines / average line | stroke-dashoffset draw, 1.8–2.2s, start .6–.9s |
| Bars | scaleY 0→1 from bottom, 1s, stagger ~60 ms left-to-right |
| Progress bars | scaleX 0→1 from left, 1.2s, start .6s |
| Tile hover | translateY −4px, border to 22% white, .55s; photo inside scales 1.05 over 1.6s |
| Press | scale .97 |
| Mic / record button | expanding ring pulse, 2.4s infinite (record: 1.8s, 14–18px spread) |
| Dock enter | translateY 30→0, scale .96→1, 1s, start .6s |
| Autolog window | translateY 40, scale .96, blur 10 → none, 1s |
| Transcript entities | highlight background sweeps 0→100% width, .8s, entities staggered .2s in reading order |
| Live caret | 2px peach bar with glow, 1s step blink |
| Waveform bars | scaleY .3↔1, 1s, randomized delays 0–.4s |
| Breathing orb (Mind) | 8s loop: scale .62→1 (inhale 4s incl. hold) → .62 (exhale); text crossfades “Breathe in” / “Breathe out” |
| Detection tags (Fuel photo) | pop in with `cubic-bezier(.3,1.4,.5,1)`, .6s, staggered .25s; anchor dot has a ping ring |

## 5. Components

**Ambient background** — `<img class="vt-ambient">` (screen photo) + `<div class="vt-vignette">`, both absolutely positioned behind content. Photo per screen: Today → hero-balance-sunset, Body & Autolog → tennis-clay-court, Fuel → meal-raspberries, Mobile Mind → misty-hills (full-bleed, not blurred).

**Top navigation (desktop)** — glass pill, full content width, height 60, radius 999, top 20px. Left: logo mark (pulse line in peach) + “vital” 17px/600. Center: tabs Today · Body · Fuel · Health · Mind · Social, each 40px tall pill; active tab = `#F2EFE9` bg + `#0A110E` text 500; inactive 64% white, hover 7% white bg. Right: search, notifications (peach dot with glow), 40px avatar with 20% white border.

**Ask VITAL dock (desktop)** — fixed bottom-center, 26px from bottom, width 620 (max 100%), height 64, light `#F2EFE9` at 94%, `--vt-shadow-dock`. Contents: logo mark, placeholder (55% ink), `⌘K` chip, 46px dark circle with peach mic icon (breathing). Placeholder text changes per screen (“Ask VITAL or log anything…”, “Log a session or ask about your training…”, “Describe a meal or drop a photo…” with a camera icon on Fuel).

**Floating tab bar (mobile)** — glass pill 16px from sides and 22px from bottom, height 68, background `rgba(20,28,24,.7)`. Five slots: Today, Body, **center mic** (56px peach circle raised −26px with a 4px `#0A110E` ring and breathing glow), Fuel, Mind. Active slot = 48px circle at 14% white; inactive icons 60% opacity.

**Metric strip** — one glass tile split into 4 equal cells with 8% white vertical dividers. Each cell: label → number (44px) + 70×28 sparkline in the metric's accent → one-line fact (accent color if it is a trend).

**Photo briefing card** — full-bleed photo, left-to-right dark gradient (78% → 0), label top-left, then a 34px light-weight headline with the key number in 500, one muted fact line, and a light pill button.

**Goal rings** — three concentric SVG rings (r 78/60/42 at 180 viewBox, stroke 12, round caps) on 7% white tracks: Move (peach), Fuel (mint), Recover (`#F2EFE9`). Glow filter on value strokes. Legend beside: colored dot + name, then value as `68 / 80 MIN`.

**Bar chart** — rounded 6–8px bars with vertical gradient (accent at 55–100% → 6–12%); older weeks lighter. Rest days are a 2–4px line. Today's peak bar is peach with glow. Overlay a 7-day average polyline in `#F2EFE9` with `drop-shadow(0 0 6px rgba(242,239,233,.55))`, `vector-effect: non-scaling-stroke`. Legend bottom-right; mono date ticks bottom-left. Horizontal gridlines at 6% white.

**Stat card (Autolog)** — 18–20px padding, radius 20; label then Metric M number. Variants: neutral glass, mint tint, peach tint, light (`#F2EFE9`, used only for the final computed value such as Load).

**Segment bar** — 8–10px tall, flex segments with 4px gaps, proportional to minutes, mint at increasing opacity (35% → 70% → 100% + glow); mono legend under it.

**Meal photo card** — tall (400px desktop) full-bleed photo with bottom gradient to 85% dark; label (time), item title 16/500, kcal as Metric S with unit “KCAL · 32 G P”.

**Session row** — grid `74px | 1fr | 130px | 100px | 20px`: mono date, title + muted detail, mono “80 MIN · RPE 8”, number + AU, chevron. Rows separated by 7% white lines; hover 4% white.

**Transcript with entities** — sentence in display weight 300; recognized spans wrapped in `.vt-entity--sport|time|detail|effort` that sweep in. Ends with the live caret while listening.

**Camera HUD (mobile scan)** — full-bleed camera; top and bottom dark gradients; four 34px corner brackets (2px light lines, 14px radius) framing the subject; mint scan line sweeping top→bottom 3.2s; side glass readout with live angle (40px) and “TRACKING” in mint; bottom glass instruction panel with mint progress ring “3/5”; shutter-style pause button (76px).

## 6. Screens

### Desktop (1440 wide; content max 1320)

**Today** (`reference/app-desktop/today.html`)
1. Nav · 2. Greeting row: label “Synced 12:04 · Sunday 25 October” with mint live dot; display “Good afternoon, **Maya**”; Day/Week/Month segmented control (glass) on the right.
3. Metric strip: Load 7 days 1,910 AU (+18% vs 4-week avg, peach) · Resting HR 52 BPM (−3 vs 30-day avg, mint) · Sleep 7:20 H (23:10 – 06:30) · Protein 84 G (70% of 120 g goal).
4. Bento row (330px): photo briefing (7 cols) + goal rings (5 cols).
5. Bento row (180px): this week's bars (4) · Up next list with 38px photo thumbs (4) · Water tile on water photo with glass panel 1.25 / 2.5 L (4).
6. Dock.

**Body** (`body.html`) — title “19–25 **October**” with label “Body · Week 43”; sub-nav pills (Activities, Training load active, Body scan, Progress). Row (400px): 28-day chart (8 cols; hero number 64px “1,910 AU THIS WEEK” + peach chip “+18% VS 4-WK AVG”; 7D/28D/90D toggle) + body-scan photo card (4 cols; grayscale sprinter, glass result “118°”, “+6° SINCE 14 SEP”, “Right knee · retest 28 Oct”, “Start →”). Row (210px): load by sport (4 cols, thin glowing bars) + sessions list (8 cols, 3 rows).

**Fuel** (`fuel.html`) — title “**1,840** of 2,100 kcal”; sub-nav (Today, Recipes, Meal plan, Groceries). Row (400px): macro donut (4 cols; segments protein `#F2EFE9`, carbs mint, fat peach; center “1,840 KCAL”; legend with /goal) + four meal photo cards (2 cols each). Row (200px): micronutrients % daily value (5) · drinks log (4) · fluids photo tile 2.1 / 2.5 L (3).

**Autolog** (`autolog.html`) — full-screen modal state. Tennis photo as ambient (opacity .55), radial vignette. Top-left logo, top-right “Close ESC” glass pill. Centered glass window 980 wide, radius 36, `rgba(16,24,20,.62)`, blur 40: header label “Listening · new private entry” with peach dot + entry-type chips; transcript with entities; record button (52px peach, pulsing) + waveform + timer + photo/watch icon buttons. Lower band (4% white): four stat cards (Sport, Duration mint, Effort peach, Load light), segment bar with legend “LONGEST SINCE 4 OCT”, Edit (ghost) + “Save session ↵” (light).

### Mobile (390 × 844)

**Today** (`reference/app-mobile/today.html`) — ambient hero photo top 70% fading to bg. Header: 42px avatar, label “Sun 25 Oct”, “Hi, **Maya**”, glass bell. Rings tile (148px rings + three legend values). Photo briefing card (176px). Two sparkline tiles (Resting HR, Load 7D). Floating tab bar.

**Autolog** (`autolog.html`) — ambient tennis. Header label “Listening · 0:06” + close. Transcript 30px with entities: “**Ran** for **45 minutes** this morning, **RPE 6**”. Big waveform and 72px record button centered. Bottom: label “Running · today 07:10 / Ready”, three stat cards (Time mint, Effort peach, Load light 270 AU), Edit + “Save run →”.

**Body scan** (`body-scan.html`) — Camera HUD component. Title chip “Shoulder elevation” with pulsing peach dot, step “4/7”. Side readout “Left arm 162°”. Instruction: “Raise both arms slowly overhead / Hold at the top for one second. Stop if anything hurts.” Retry · pause · Skip.

**Fuel photo** (`fuel-photo.html`) — photo fills top 470px with detection tags (“Strawberries · 150 g”, “Blueberries · 80 g”) and ping dots. Sheet rises from 430px: label “2 items detected”, “95 KCAL” (54px), “+ Add item”; four macro mini-cards (Vit C card in peach tint); “Add to it” chips; Edit + “Save snack →”.

**Mind** (`mind-breathe.html`) — full-bleed misty landscape (not blurred) with slow zoom; header “Mind · VITAL Reset / Breathe **4–6**”; centered breathing orb (240px glass circle + soft halo) with crossfading “Breathe in / Breathe out” and “3:12 LEFT”; bottom: glass segmented 2/5/10/20 min, three photo session cards (Wind-down, Focus, Journal).

### Website
`reference/website/landing.html` is the light marketing site (cream `#F4F1EC`, ink `#0F1F1A`, same Geist type). It intentionally contrasts with the dark app. Keep it as is unless told otherwise.

## 7. Copy & data formatting

- Load: `1,910 AU` · Heart rate: `52 BPM` · Sleep: `7:20 H` and range `23:10 – 06:30` · Mass: `84 G`, `4,860 kg` · Volume: `2.1 L`, `250 ML` · Energy: `1,840 kcal`.
- Units in UI are uppercase mono (`AU`, `BPM`, `MIN`); in sentences they are lowercase (“80 min”).
- Dates: labels `SUN 25 OCT`, titles “19–25 October”, sentences “since 14 Sep”.
- Comparisons are explicit: “+18% vs 4-week avg”, “−3 vs 30-day avg”, “70% of 120 g goal”.
- Use the real minus sign (−) and en dash (–).
- Sample user for mockups: Maya Haddad (replace with real profile data).

## 8. Accessibility

- Body text ≥ 4.5:1 on the dark canvas (muted text is 64% white for this reason; do not go lower). Labels at 60%.
- Charts and rings: `role="img"` with an `aria-label` that states the values (“Move 82 percent, Fuel 70 percent, Recover 90 percent”).
- Icon-only buttons have `aria-label`. Decorative SVG/images `aria-hidden="true"` / `alt=""`.
- Segmented controls: `role="group"` + `aria-pressed`, or `role="radiogroup"` + `role="radio"` + `aria-checked`.
- Glass fallback: if `backdrop-filter` is unsupported, tiles use solid `#121A16`.
- Reduced motion disables every animation (see tokens).

## 9. Implementation notes

- **Web (recommended: Next.js + React + TypeScript + Tailwind).** Import `tokens/tokens.css` globally and add `tokens/tailwind.preset.js`. Build the components in §5 as React components; port markup from the reference files (they are plain HTML/CSS and can be copied nearly 1:1). CSS animations are enough; Framer Motion is optional for orchestrated enters.
- **Mobile (React Native / Expo).** `expo-blur` `BlurView` (intensity ~40, tint "dark") for glass; `react-native-svg` for rings, sparklines and the donut; `react-native-reanimated` for the enter, ring, bar and breathing animations; `expo-linear-gradient` for vignettes and photo overlays. The ambient background = the photo with `blurRadius` ~60 at 50–60% opacity under a gradient.
- **Performance:** limit simultaneous `backdrop-filter` layers (≈10 per screen). Use `will-change: transform` only on animating elements. Ambient images can be pre-blurred, low-res versions (e.g. 200 px wide) since they are blurred anyway.
- **Images:** `/assets/images` — Pixabay Content License (free for commercial use, no attribution required). Replace with your own photography when available; keep the warm, natural-light, real-people style.
