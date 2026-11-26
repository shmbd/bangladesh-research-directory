import type { NextConfig } from "next";

const BACKEND_ORIGIN = process.env.BACKEND_ORIGIN || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${BACKEND_ORIGIN}/api/v1/:path*`,
      },
      {
        source: "/api/docs",
        destination: `${BACKEND_ORIGIN}/api/docs`,
      },
      {
        source: "/api/openapi.json",
        destination: `${BACKEND_ORIGIN}/api/openapi.json`,
      },
    ];
  },
};

export default nextConfig;
