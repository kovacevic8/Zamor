import type { NextConfig } from "next";
import { backendOrigin } from "./src/lib/server/backend";

/**
 * The browser only ever talks to this origin. `/api/*` is proxied to the backend so the
 * httpOnly auth cookie set by FastAPI is first-party (see docs/API.md, "CSRF posture").
 * Override the backend address with `API_URL` (server-side only, never exposed to the client).
 *
 * The rewrite keeps Next's default proxy limits (10 MB body, 30 s). The one large upload,
 * `POST /api/v1/imports/apple-health`, has its own streaming route handler
 * (`src/app/api/v1/imports/apple-health/route.ts`), which takes precedence over this rewrite.
 */
const nextConfig: NextConfig = {
  // A self-contained server (`.next/standalone/server.js`) for the production image (Dockerfile).
  output: "standalone",
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendOrigin()}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
