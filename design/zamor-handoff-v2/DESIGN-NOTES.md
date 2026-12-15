# Zamor landing page: notes

## What is here
- `Main.dc.html`: the landing page, all 19 sections in the reference's order. Fluid: 1440 down to 390.
- `Phone.dc.html`: the same page in a 390 x 844 frame (scrolls in Play).
- `PhoneMenu.dc.html`: the open phone menu.
- `States.dc.html`: header over white and over black, link and pill hover, open question row, both tabs, form error and joined.
- One stylesheet (`zamor-site.css`) and the pictures are stored as uploads of the canvas.

## Pictures: read this first
No photo generator was available, so nothing here is a photograph.
- Rendered stand-ins at the listed sizes: 01 hero, 02 court, 04 review, 05 ribbons, 07 to 12 backdrops, 17 tennis card.
- Blurred placeholders, labelled on the page: 03, 06, 13, 14, 15, 16, 18, 19 (the shots with people).
- 20 round crops come from 02, 17, 01 and 05, because 06 and 14 are placeholders.
- Screens supplied: simple, detailed, body, review, ask, history. Not supplied: today, voice, trends.
  - Hero uses `app-screen-simple` (it is the Today tab).
  - "Voice or text" uses `app-screen-ask` (it shows the voice wave and microphone). Swap for `app-screen-voice`.
  - "Weekly heatmap" shows an empty phone that asks for `app-screen-trends`.
- `logo-zeta-icon.svg` was not supplied; the zeta mark is redrawn as a stroke. Swap in the real file.

## Where it differs from the reference, and why
- Logo wall shows 12 sports; awards row shows four tracked figures; quote and testimonial are signed by Zamor (rule 1).
- Round "faces" are object crops; the closing pill has no faces (rule 6).
- How it works has four rows, Work has five items (one wide, four tall cards), Record has five cells (the fifth spans the row), Insights has seven cards in four columns: all from the content file.
- Testimonial has no carousel dots: there is one statement.
- Work pictures have no pointer-following pill: there is no project page to open.
- Closing call is a real form (email, checkbox, Join). Its three messages are new copy: "Enter a valid email address.", "Tick the box to confirm you're 13 or older.", "You're on the list. We'll tell you when the beta opens."
- "Example data" tags sit on the hero and tab pictures so screenshot numbers are labelled (rule 3).
- Small grey text on white is #6B6B6B, not #808080 (rule 8). Tap targets are 40px or more; the phone pill and menu links are 48px.
- Hero media is a slow CSS zoom with a light sweep and a floating phone, not a video file.
- Statements reveal word by word on entering the screen (timed), not tied to scroll position.
- Phone footer columns stack open instead of collapsing: there are only three short ones. Swipe rows have no dots.
- "Log in", "Privacy notice" and "Terms of use" point at placeholders (`#login`, `#privacy-notice`, `#terms`).

## Final values
- Colours: page #FAFAFA, ink and black bands #080808, greys #808080 (large text), #6B6B6B (small text on white), #B2B2B2 (text on black), #E5E5E5 (rules, light pill). Rules on black: white at 15%. Form error: #FFB4A8.
- Type: Geist, -0.02em. 400 everywhere; 500 names; 300 centred statement; 600 open tab title.
  Hero 40/44 (phone 28/32), section 32/38.4 (phone 24/30), statements 32/40, side heading 24/28.8, item title 18/25.2, body 16/22.4, small 14/19.6, big list 56/60 (phone 32/42), figures 40 and 72, tags 12.
- Spacing: gutter 48 (phone 16), sections 120 top and bottom (phone 72), 12 columns with 24 gaps, 48 under a hairline.
- Corners: pictures 8, tags 2, pills fully round. Pills 40 tall, 14px text, 16 side padding.
- Top: announcement 44, header 60, fixed while scrolling; header turns dark over black bands.
- Motion: rise and fade 0.8s with 70ms stagger; words 0.6s at 42ms steps; hero zoom 26s; all off with reduced motion or the Motion tweak.
