const path = require("path");

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: "standalone",
  webpack: (config) => {
    config.resolve.alias = {
      ...(config.resolve.alias ?? {}),
      "@vercel/analytics/next$": path.resolve(
        __dirname,
        "lib/vercel-analytics-next.tsx"
      ),
    };

    return config;
  },
};

module.exports = nextConfig;
