# VITAL — Design handoff

Everything Claude (or any developer) needs to build the VITAL app in the dark "spatial glass" style.

```
vital-design-handoff/
├── PROMPT.md                 ← copy-paste prompt for Claude Code
├── DESIGN.md                 ← the design spec: rules, tokens, motion, components, every screen
├── tokens/
│   ├── tokens.css            ← CSS variables, .vt-glass / .vt-ambient helpers, keyframes
│   └── tailwind.preset.js    ← same tokens as a Tailwind preset
├── reference/                ← open in a browser: working HTML of each screen (with animations)
│   ├── app-desktop/          today · body · fuel · autolog
│   ├── app-mobile/           today · autolog · body-scan · fuel-photo · mind-breathe
│   └── website/              landing (light marketing site)
└── assets/images/            ← the 22 photos used (Pixabay license, free for commercial use)
```

## How to use it

1. Unzip into your project, e.g. as `/design`.
2. Open `PROMPT.md`, fill in the stack line, and paste the prompt into Claude Code in that project.
3. Claude reads `DESIGN.md`, uses the tokens, and matches each screen to its file in `reference/`.

Tip: open the reference files in Chrome or Safari to see the motion. Desktop references are designed at 1440 px wide; mobile references are 390 × 844.
