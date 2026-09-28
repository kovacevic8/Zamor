import type { NextConfig } from "next";

/**
 * The browser only ever talks to this origin. `/api/*` is proxied to the backend so the
 * httpOnly auth cookie set by FastAPI is first-party (see docs/API.md, "CSRF posture").
 * Override the backend address with `API_URL` (server-side only, never exposed to the client).
 */
const API_URL = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${API_URL}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
