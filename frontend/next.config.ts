import type { NextConfig } from "next";

const backendOrigin = (process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      { source: "/api/v1/:path*", destination: `${backendOrigin}/api/v1/:path*` },
      { source: "/health", destination: `${backendOrigin}/health` },
      { source: "/openapi.json", destination: `${backendOrigin}/openapi.json` },
      { source: "/api-docs", destination: `${backendOrigin}/docs` },
    ];
  },
};

export default nextConfig;
