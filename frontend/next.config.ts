import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Static export: Vercel serves prebuilt HTML; API calls go direct to
  // NEXT_PUBLIC_API_BASE (rewrites are incompatible with output: "export";
  // cacheComponents/partialPrefetching are not yet supported with it either).
  // trailingSlash emits route/index.html so Vercel's static handler resolves
  // /exceptions → /exceptions/ → index.html (flat exceptions.html 404s).
  output: "export",
  trailingSlash: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
