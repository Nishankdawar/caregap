import type { NextConfig } from "next";

// Built to static files and served by FastAPI, so there is no second server or CORS.
const nextConfig: NextConfig = {
  output: "export",
  turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } } },
};

export default nextConfig;
