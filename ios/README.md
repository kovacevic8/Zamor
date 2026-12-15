# Zamor for iPhone

A native SwiftUI shell around the Zamor app, in the VITAL look (docs/DESIGN.md section 16).
The launch screen, the connection screen and the container are native; the screens themselves
(Today, Body, Trends, History, logging, sharing, teams) are the app served by a Zamor server,
shown in a `WKWebView`. Inside the app the log in and sign up screens use the dark app look.

This is a stopgap, not Phase 8 of the roadmap (React Native with native modules).

## Run it

1. Start a Zamor server the phone can reach (same Wi-Fi), for example:
   `API_URL=http://localhost:8000 npm run build && API_URL=http://localhost:8000 npx next start -H 0.0.0.0 -p 3141`
   in `frontend/`, with the backend running.
2. Open `Zamor.xcodeproj` in Xcode.
3. Set the server address: target **Zamor > Build Settings > ZAMOR_SERVER_URL** (Debug). It can
   also be changed on the phone, on the "Can't reach Zamor" screen.
4. Simulator: pick an iPhone and press Run.
   Phone: plug it in, select it, choose your team under **Signing & Capabilities**, press Run.
   The first time, iOS asks to allow local network access; allow it.

## Files

- `Zamor/ZamorApp.swift`, `RootView.swift`: app entry, launch and connection screens.
- `Zamor/AppWebView.swift`: the web view (cookies kept, pull to refresh, outside links in Safari).
- `Zamor/Theme.swift`: VITAL tokens, ambient background, glass tile, mono label.
- `Zamor/Server.swift`: server address handling.

## Without the log in screen (development preview)

Start the backend with `DEMO_LOGIN_ENABLED=true` and the frontend with `DEMO_LOGIN=1`. Opening
the app then goes straight to Today as one shared "Demo" athlete (`GET /api/v1/auth/demo`,
`backend/app/api/routes/demo.py`). Anyone who can reach the server is that athlete, so this is
for a private network only; production configuration refuses the setting. Leave both unset to
get the normal sign up and log in back.
