# Prompt to give Claude

Put the whole `vital-design-handoff` folder in your project (for example at `/design`), then paste the prompt below into Claude Code — or attach the folder's files in a Claude chat and paste it there.

Edit the bracketed parts first.

---

```
You are implementing the UI for VITAL, a health and training app. The complete design handoff is in /design:

- /design/DESIGN.md — the design spec. Read it fully before writing code. Follow its "Non-negotiable rules" exactly.
- /design/tokens/tokens.css — CSS variables, glass/ambient helpers and keyframes. Import globally; do not invent new colors, radii, shadows or easings.
- /design/tokens/tailwind.preset.js — the same tokens for Tailwind.
- /design/reference/ — pixel references for every screen as plain HTML/CSS. Open and match them: layout, sizes, spacing, copy, colors and animations. When DESIGN.md and a reference disagree on visuals, the reference wins.
- /design/assets/images/ — the photos the references use.

Stack: [Next.js 15 + React + TypeScript + Tailwind]   (mobile later: [Expo / React Native])

Task:
1. Set up the design foundation: fonts (Geist, Geist Mono), tokens.css, the Tailwind preset, and the reduced-motion rule.
2. Build these reusable components from DESIGN.md §5, each in its own file, typed props, no hard-coded data:
   AmbientBackground, GlassTile, TopNav, AskDock, MetricStrip, PhotoBriefingCard, GoalRings, LoadBarChart (with 7-day average line),
   StatCard, SegmentBar, MealPhotoCard, SessionRow, Transcript (with entity highlighting), MobileTabBar, CameraHUD, BreathingOrb.
3. Build the screens, matching the reference files:
   [Desktop: Today, Body, Fuel, Autolog]   [Mobile: Today, Autolog, Body scan, Fuel photo, Mind]
   Use the sample data shown in the references as typed mock data in /lib/mock.ts so I can swap in real data later.
4. Reproduce every animation listed in DESIGN.md §4 (enter stagger with blur, ring draw, bar grow, sparkline draw, dock enter, mic breathing, transcript entity sweep, breathing orb). Respect prefers-reduced-motion.
5. Accessibility per DESIGN.md §8: real buttons/links, aria-labels on icon buttons, role="img" + value summaries on charts, 44px touch targets.

Rules:
- Dark theme only (#0A110E background with the blurred photo ambient light). Only two accents: #FF9F6E and #8FE3B9.
- Metrics are Geist weight 300 with mono units. Labels are mono uppercase. Never bold a metric.
- UI copy is factual and shows single values — no "estimated", "±", ranges, "pending" or confidence labels.
- Do not add features, screens or copy that are not in the references unless I ask.

Work screen by screen. After each screen, open it next to its reference file and fix any visual differences before moving on. Start with the foundation and the Today (desktop) screen, then show me.
```

---

## Shorter follow-up prompts you can use

- “Compare `/app/today` with `/design/reference/app-desktop/today.html` side by side and list every visual difference, then fix them.”
- “Build the mobile versions in Expo following DESIGN.md §9 (BlurView, react-native-svg, Reanimated).”
- “Connect the Today screen to the real API at `[endpoint]`; keep the formatting rules from DESIGN.md §7.”
- “Add the Health and Social tabs in the same style as Body and Fuel, using the patterns in DESIGN.md §5.”
