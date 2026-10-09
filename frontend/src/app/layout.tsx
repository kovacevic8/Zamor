import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";

// Icons come from the file conventions src/app/icon.svg and src/app/apple-icon.png. Do not add
// `icons` here: a config value makes Next drop the file-based icons entirely.
export const metadata: Metadata = {
  title: {
    default: "AthleteOS",
    template: "%s · AthleteOS",
  },
  description: "Describe your training in your own words. AthleteOS keeps track.",
  applicationName: "AthleteOS",
  appleWebApp: {
    capable: true,
    title: "AthleteOS",
    statusBarStyle: "default",
  },
  formatDetection: {
    telephone: false,
  },
  // Next emits the standard `mobile-web-app-capable`; older iOS only reads the apple- prefixed tag.
  other: {
    "apple-mobile-web-app-capable": "yes",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f7f9" },
    { media: "(prefers-color-scheme: dark)", color: "#0f1216" },
  ],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-surface focus:px-4 focus:py-3 focus:text-foreground"
        >
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
