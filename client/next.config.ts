import type { NextConfig } from "next";

// Where the FastAPI server lives. The browser only sees the Next origin. The
// /api rewrite keeps the session cookie on this origin and lets FastAPI own
// the login/callback/logout redirects.
const API_ORIGIN =
  process.env.API_ORIGIN ??
  process.env.BACKEND_URL ??
  "http://localhost:8000";

const nextConfig: NextConfig = {
  serverExternalPackages: [],
  turbopack: {
    root: process.cwd(),
  },
  async rewrites() {
    return {
      afterFiles: [
        { source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` },
      ],
    };
  },
  async headers() {
    return [
      {
        source: "/sw.js",
        headers: [
          {
            key: "Cache-Control",
            value: "no-cache, no-store, must-revalidate",
          },
        ],
      },
      {
        source: "/(.*)",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
          {
            key: "Strict-Transport-Security",
            value: "max-age=31536000; includeSubDomains",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
