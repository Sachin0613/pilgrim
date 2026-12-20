import type { NextConfig } from "next";

const BACKEND =
  process.env.API_PROXY_TARGET || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Browser always calls same-origin /api/*; the Next server proxies to the
  // FastAPI backend. Works in dev, preview and production (set
  // API_PROXY_TARGET to the deployed Render URL on Vercel).
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${BACKEND}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
