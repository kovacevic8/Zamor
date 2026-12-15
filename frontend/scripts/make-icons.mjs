// Generates the PWA icons (public/icons/icon-192.png, icon-512.png), the Apple touch icon
// (src/app/apple-icon.png, a Next.js file convention) and the iPhone app icon
// (../ios/Zamor/Assets.xcassets/AppIcon.appiconset/icon-1024.png): the Zamor mark, a lower-case
// Greek zeta in peach on the evergreen canvas lit from above (the same path as
// src/components/site/ZetaMark.tsx and src/app/icon.svg). Square with no rounded corners and no
// transparency: iOS and Android apply their own mask. Rendered with the Chromium that Playwright
// installs (a dev dependency). Run with `npm run make:icons`; the output is committed, so this
// only needs re-running when the brand colours or the mark change.
import { chromium } from "@playwright/test";
import { existsSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ZETA = "M7.25 4.5H16.75C13 7.2 8 10.2 8 13.4C8 15.6 9.8 16.3 12 16.3H13.6C15.4 16.3 16.6 17.3 16.6 18.7C16.6 19.8 15.9 20.6 14.7 21";
const root = join(dirname(fileURLToPath(import.meta.url)), "..");

function svg(size) {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 24 24">
  <defs>
    <radialGradient id="glow" cx="50%" cy="0%" r="95%">
      <stop offset="0" stop-color="#FF9F6E" stop-opacity=".5"/>
      <stop offset=".55" stop-color="#FF9F6E" stop-opacity=".09"/>
      <stop offset="1" stop-color="#0A110E" stop-opacity="0"/>
    </radialGradient>
    <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation=".55"/></filter>
  </defs>
  <rect width="24" height="24" fill="#0A110E"/>
  <rect width="24" height="24" fill="url(#glow)"/>
  <g transform="translate(12 12.4) scale(.74) translate(-12 -12.75)" fill="none" stroke="#FF9F6E" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
    <path d="${ZETA}" filter="url(#soft)" opacity=".6"/>
    <path d="${ZETA}"/>
  </g>
</svg>`;
}

const targets = [
  [192, join(root, "public/icons/icon-192.png")],
  [512, join(root, "public/icons/icon-512.png")],
  [180, join(root, "src/app/apple-icon.png")],
];
const iosIcons = join(root, "../ios/Zamor/Assets.xcassets/AppIcon.appiconset");
if (existsSync(iosIcons)) targets.push([1024, join(iosIcons, "icon-1024.png")]);

const browser = await chromium.launch();
for (const [size, file] of targets) {
  const page = await browser.newPage({ viewport: { width: size, height: size }, deviceScaleFactor: 1 });
  await page.setContent(`<body style="margin:0">${svg(size)}</body>`);
  mkdirSync(dirname(file), { recursive: true });
  await page.screenshot({ path: file, omitBackground: false });
  await page.close();
  console.log(file);
}
await browser.close();
