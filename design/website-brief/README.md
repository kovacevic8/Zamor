# Zamor website: brief for Claude Design

Start here. This folder is everything needed to design the Zamor public website.

## The request in one sentence

Design the Zamor website so it looks **as close to identical as possible** to
https://www.plugandplaydesign.co.uk/ (same layout, type, spacing, colours, rhythm, motion),
with Zamor's own words, numbers, screenshots and realistic generated photos in place of theirs.

## Prompt to paste into Claude Design

> Design a one-page marketing website for **Zamor**, a training log for athletes.
> Match the attached reference site (plugandplaydesign.co.uk, the `reference-desktop-*.jpg` and `reference-phone-*.jpg` screenshots)
> as closely as possible: same section order, layout grid, type sizes, colours, spacing and
> motion. The exact measurements are in `02-reference-spec.md`. Use only the text in
> `03-content.md` and follow the rules in `05-rules.md`. Generate realistic photos from the list
> in `04-images.md`. Use the real app screenshots in the `app-screen-*.jpg` files wherever the
> reference shows a product or interface. Deliver what `06-what-to-send-back.md` asks for.

## Files

| File | What it is |
|---|---|
| `01-product.md` | What Zamor is, who it is for, what the site must achieve |
| `02-reference-spec.md` | The reference site measured: tokens, every section top to bottom, phone layout, motion |
| `03-content.md` | Zamor's text for every slot of the reference layout |
| `04-images.md` | Every picture needed, with size and a generation prompt |
| `05-rules.md` | Wording and honesty rules that cannot be broken |
| `06-what-to-send-back.md` | What to hand back so it can be built |
| `reference-desktop-01…22.jpg`, `reference-phone-01…22.jpg` | The reference site, screen by screen (1440px and 390px wide) |
| `current-site-desktop.jpg`, `current-site-phone.jpg` | The site as built today (full page), for comparison |
| `logo-zeta-icon.svg` | The Zamor mark (a Greek zeta) |
| the `app-screen-*.jpg` files | Real screenshots of the Zamor app (390x844 at 2x) |
| `content-copy.ts` | The same text as `03-content.md`, as the code stores it |
