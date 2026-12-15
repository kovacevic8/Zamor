# The reference site, measured

Source: https://www.plugandplaydesign.co.uk/ at 1440x900 and 390x844. Screenshots are the
`reference-desktop-*.jpg` and `reference-phone-*.jpg` files. Values below were read from the live page's computed styles.

## Tokens

| Token | Value |
|---|---|
| Typeface | Geist (sans), weight 400 almost everywhere; 500 for small names; 300 for the big centred statements |
| Letter-spacing | -0.02em on all text |
| Page background | `#FAFAFA` |
| Ink | `#080808` |
| Black band background | `#080808` |
| Greys | `#808080` (secondary text, second tone of headings), `#B2B2B2` (text on black, big list), `#E5E5E5` (light pill, rules) |
| Body text | 16px / 22.4px |
| Small text | 14px / 19.6px |
| Hero heading | 40px / 44px |
| Section heading | 32px / 38.4px |
| Side heading | 24px / 28.8px |
| Item title | 18px / 25.2px |
| Big list | 56px / 56px |
| Big figures | 40px (inline figure), 72px (figure cells) |
| Page gutter | 48px each side at 1440; 16px on phone; content runs full width (no narrow max width) |
| Section spacing | 120px top and bottom |
| Corners | pictures 8px; small tags 2px; buttons fully round |
| Buttons | pill, 40px tall, 14px text, 16px side padding; black on white pages, `#E5E5E5` on black bands |
| Rules | 1px hairlines (`#E5E5E5` on white, white at ~15% on black); the awards row uses a dashed border |

**Two-tone headings** are the signature: the first sentence in ink, the rest in `#808080`, same
size, running on.

## Top of the page (fixed while scrolling)

1. **Announcement bar:** black, 44px, one centred 14px line in `#E5E5E5` with a small arrow.
2. **Header:** 60px. Wordmark left (about 24px, weight 500). Five 14px links centred.
   One black pill right. Background `#FAFAFA` at 95% with blur. Over black bands the header
   turns transparent-dark, text turns white and the pill turns light.

## Sections, top to bottom (desktop)

| # | Background | What the reference shows | Layout notes |
|---|---|---|---|
| 1 | white | **Hero.** Small grey label, then a two-tone 40px heading on two lines. Nothing else. | Starts 120px below the header, left aligned |
| 2 | white | **Hero media.** One full-width picture/video, about 810px tall, 8px corners, with a device showing an interface in the middle | Full width inside the gutters |
| 3 | white | **Logo wall.** One centred 16px grey line, then 12 grey client logos | 4 columns x 3 rows, about 1020px wide, centred |
| 4 | white | **Big list.** Six service names, 56px, grey; each darkens on hover and links to a page | Left aligned, stacked |
| 5 | black | **Statement.** Four small overlapping round faces, then a centred 32px weight-300 sentence (white, fading to grey), then a light pill | Centred, about 900px wide |
| 6 | black | **Three ideas.** A 24px two-tone heading that stays fixed on the left while the right column scrolls: three rows, each a 290x345 picture with an 18px title and 16px grey paragraph beside it | Hairline above; columns about 5/12 and 7/12 |
| 7 | black | **One result.** Left: 24px heading, 16px grey paragraph, a 40px figure with a hairline on its left and a 14px caption, a light pill. Right: a large picture (about 880x580, 8px corners) with a chart card on it and small caption chips | Columns about 4/12 and 8/12 |
| 8 | black | **Awards.** Left: 24px heading. Right: four cells in a dashed-border row, each a white logo with a 14px grey name under it | Hairline above |
| 9 | white | **Work.** A 32px two-tone title on two lines, then six case studies. Each is a large picture (about 660px tall, 8px corners, a "View Project" pill that follows the pointer) with a caption row under it: name (14px, weight 500), one grey line, small tags, and on the right a 32px figure with a hairline on its left and a 14px caption. Ends with a centred black pill | Mostly full width; one row holds four tall cards |
| 10 | white | **Quote.** A centred 32px quote (ink fading to grey), a small round face, a name and a role on two 14px lines | About 820px wide |
| 11 | black | **Statement, left aligned.** One 32px sentence, white then grey | About 820px wide |
| 12 | black | **Tabs with a picture.** Left: three stacked rows separated by hairlines; the open one shows a 16px bold title and a 14px paragraph, the others only their 14px titles. Right: a large picture that changes with the open row | Columns about 4/12 and 8/12 |
| 13 | black | **Record.** Left: 24px heading. Right: four hairline-bordered cells in a 2x2 grid, each about 370px tall, with a 72px figure at the top and a 14px caption at the bottom | Hairline above |
| 14 | black | **A good fit.** Left: 24px heading, a long 14px paragraph, a light pill. Right: a large dark picture with small tilted tiles floating in it and a short centred line | Hairline above |
| 15 | black | **Testimonial.** A centred grey client logo, a 32px quote (white fading to grey), a round face, name and role, and four small dots (a carousel) | Hairline above |
| 16 | white | **Latest insights.** 24px heading, then three cards in a row: a picture, a 16px weight-500 title, a 14px grey date | Equal thirds |
| 17 | white | **Questions.** Left: 24px heading. Right: five rows that open, each 16px with a small chevron, hairlines between; a centred black "Load more" pill | Hairline above; columns about 4/12 and 8/12 |
| 18 | black | **Closing call.** A 32px two-tone line (white question, grey sentence), then a white pill with two small faces in it | Left aligned |
| 19 | black | **Footer.** Large wordmark left; columns of 14px links right (grey column titles, white links); address and contact; hairline; copyright line and two badges | Hairline above |

## Phone (390px)

- No announcement bar. Header: wordmark left, a three-line menu button right.
- A wide pill is **fixed to the bottom of the screen** on every section (black on white
  sections, light on black ones).
- Everything stacks in one column with 16px gutters. Hero heading about 28px, running on as one
  paragraph in two tones. The logo wall becomes 3 columns. The picture-plus-text rows become
  picture on top, text under it; some rows become swipeable with small dots.
- Footer columns collapse into rows that open.

## Motion

- Blocks rise and fade in as they enter the screen, lightly staggered.
- The big list and links change colour smoothly on hover.
- The centred statements reveal word by word from white to grey as you scroll.
- The hero media is a slow looping video.
- Everything must still read with motion turned off.
