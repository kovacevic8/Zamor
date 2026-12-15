# Zamor: build the new landing page and restyle the app

This folder is a design handoff. Everything is flat (no subfolders). Open the `.html` files in a
browser to see the target; they are plain HTML/CSS with a little vanilla JS, not production code.

The codebase is Next.js + TypeScript + Tailwind. Read the existing repo first and follow its
conventions (router, folder layout, component style, lint rules). Do not add dependencies unless
the repo already uses them or there is no reasonable alternative.

## Three jobs, in this order

### 1. Landing page (`/`)
Target: `landing.html` + `zamor-site.css`. States: `landing-states.html`.

- Build it as the site's landing page. Log in, sign up, privacy notice and terms already exist:
  do not redesign them, only let them inherit the new colours and type.
- Split into one component per section (19 sections, in the order of `landing.html`; the HTML
  comments number them to match `02-reference-spec.md`).
- Move the tokens in `zamor-site.css` into the Tailwind theme (colours, font sizes with line
  heights, the 48px/16px gutter, 120px/72px section spacing). Final values are listed at the
  bottom of `DESIGN-NOTES.md`.
- Font: Geist via `next/font` (weights 300, 400, 500, 600), letter-spacing -0.02em everywhere.
- Copy: use `03-content.md` word for word. If the repo has `content-copy.ts`, import strings from
  it instead of hard-coding; if a string here is missing there, add it there.
- Pictures: put the `.jpg` files in `public/` (follow the repo's image folder) and use
  `next/image`. App screenshots sit inside a CSS phone frame (`.ph`); never bake them into photos.
- Behaviour to port from the `<script>` in `landing.html` into React state/hooks:
  - header turns dark while a black section is under it (IntersectionObserver);
  - blocks rise and fade in on entering the screen; statements light up word by word;
  - Simple/Detailed tabs; question rows (native `<details>`); "Load more";
  - phone menu open/close; sticky bottom pill on phone;
  - early-access form: email + "I'm 13 or older" checkbox + Join, with the two error messages and
    the joined state. Wire it to the repo's existing early-access endpoint or action. If none
    exists, stop and ask before inventing a backend.
- Responsive: the mock uses a container query at 720px. Use the repo's Tailwind breakpoints
  (phone layout below `md`) unless container queries are already set up.
- Links: `#login`, `#privacy-notice` and `#terms` are placeholders. Point them at the real routes.
- Logo: the zeta mark in the HTML is a redrawn stroke. Use the repo's `logo-zeta-icon.svg`.

### 2. App restyle
Targets: `app-today.html`, `app-detailed.html`, `app-body.html`, `app-log.html`, `app-ask.html`,
`app-history.html` + `zamor-app.css`. The current app is in the `app-screen-*.jpg` screenshots.

- This is a restyle of existing screens, not new features. Keep every existing route, data
  source, calculation and piece of copy. Change layout, colour, type and components only.
- Tokens are at the top of `zamor-app.css` (near-black surfaces, Geist + Geist Mono, peach
  #FF9B6A, mint #8EE6B8, the green-to-red load scale). Add them to the Tailwind theme.
- The layout is deliberately open: no cards, boxes or bordered tiles. Content sits directly on the
  background, grouped by spacing and a few fading hairlines (`.sep`). Do not reintroduce card
  containers.
- Build the shared pieces once: top bar, floating tab bar with the + button, underlined text tabs,
  stat number, inline label/value pair, list row, primary button, the drifting background glow.
- The 3D body is the app's existing live component. `app-figure.png` is only a cut-out of a
  screenshot so the mock has a figure; do not ship it.
- All numbers and names in the mocks are sample data. Bind to real data. In particular:
  - the "Carrying the most" list on Today, the per-day bars on Detailed and "Est. load" on Decode
    are new presentations. Only build each one if the data already exists in the app; otherwise
    leave it out and say so. Do not fabricate values.
  - "Log out" moved behind the profile button; make sure it is still reachable.
  - Trends has no mock (no screenshot was available). Apply the same components to it.
  - Decode has no tab bar in the mock, and its "Step 2 of 2" label is new: drop the label if the
    flow is not two steps.

### 3. Logged-in web app on desktop
Targets: `web-today.html`, `web-body.html`, `web-log.html`, `web-ask.html`, `web-history.html` +
`zamor-web.css`. These are the same screens as job 2 at desktop width (1440), not new features.

- One responsive implementation: the phone mocks (`app-*.html`) below the repo's `md`/`lg`
  breakpoint, these layouts above it. Same components, same open, card-free style.
- Desktop swaps the floating tab bar for a top bar: wordmark, text links (Today, Body, Trends,
  History, Ask Zamor), a peach "Log session" button and the profile button.
- Today on desktop shows the detailed numbers and the body side by side. Keep the Simple/Detailed
  switch working as it does today.
- The same data caveats as job 2 apply (sample data, optional new presentations, no Trends mock).

## Rules that cannot be broken (full text in `05-rules.md`)
- No invented proof: no client logos, testimonials from people, awards, press, ratings, results.
- No medical claims. Never use: risk, injury, danger, overtraining, overload, overuse, imbalance,
  or the name of a medical condition. Load is always "estimated".
- Every example number is labelled "Example" or "Est." and loads carry the unit "AU".
- Only what exists: no wearables, device connections, imports, video analysis, food, nutrition,
  sleep scores, streaks, clubs or community features.
- Sharing is always the athlete's choice; under-18s need a parent or guardian to approve.
- Real screens only: any app interface shown on the site is an `app-screen-*.jpg`.
- Accessibility: body text 4.5:1, large text 3:1 (small grey on white is #6B6B6B, not #808080),
  tap targets at least 40px, real buttons/links/labels, and the page must read with motion off
  (`prefers-reduced-motion`).
- Do not copy anything from the reference site except layout and type treatment.

## Known gaps: do not paper over them
- No picture here is a photograph. `01, 02, 04, 05, 07-12, 17` are rendered stand-ins;
  `03, 06, 13-16, 18, 19` are blurred placeholders and carry a "Placeholder" chip on the page.
  Keep the chips until real photos replace them (prompts and sizes are in `04-images.md`).
- Missing screenshots: `app-screen-today`, `app-screen-voice`, `app-screen-trends`. The hero uses
  `app-screen-simple`; "Voice or text" uses `app-screen-ask` as a stand-in; "Weekly heatmap" shows
  an empty phone. Keep the empty phone until the real screenshot exists.
- Three form messages are new copy and need the owner's approval (see `DESIGN-NOTES.md`).

## Done when
- `/` matches `landing.html` at 1440 and 390 wide, section by section, and both header tones,
  the open phone menu and every state in `landing-states.html` are reachable.
- Each app screen matches its mock at 390 x 844 with real data.
- Lint, type-check and the existing tests pass; no banned word appears in any shipped string.
- You have listed anything you left out or could not match, and why.

## Files
- `landing.html`, `landing-states.html`, `zamor-site.css`: the website.
- `app-*.html`, `zamor-app.css`, `app-figure.png`: the app redesign (phone).
- `web-*.html`, `zamor-web.css`: the logged-in web app on desktop.
- `01-product.md` to `06-what-to-send-back.md`: the original brief.
- `DESIGN-NOTES.md`: where the design differs from the reference, and the final values.
- `NN-*.jpg`: pictures by number and slot. `app-screen-*.jpg`: real app screenshots.
