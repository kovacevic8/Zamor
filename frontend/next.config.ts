import type { NextConfig } from "next";

/**
 * The browser only ever talks to this origin. `/api/*` is proxied to the backend so the
 * httpOnly auth cookie set by FastAPI is first-party (see docs/API.md, "CSRF posture").
 * Override the backend address with `API_URL` (server-side only, never exposed to the client).
 */
const API_URL = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  experimental: {
    // Phase 6: the Apple Health export upload (`POST /api/v1/imports/apple-health`) goes through
    // this rewrite. With a request proxy present, Next buffers bodies and cuts them at 10 MB by
    // default, which breaks real exports (often hundreds of MB): allow the backend's
    // IMPORT_MAX_UPLOAD_BYTES (512 MB) plus multipart overhead. The backend still enforces its
    // own cap (413). The import is synchronous, so the rewrite's 30 s default timeout is raised.
    proxyClientMaxBodySize: "520mb",
    proxyTimeout: 300_000,
  },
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
