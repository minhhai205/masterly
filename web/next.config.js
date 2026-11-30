/** @type {import('next').NextConfig} */
const nextConfig = {
  // Do not generate AGENTS.md / CLAUDE.md into the project on `next dev`.
  agentRules: false,
  // Uploads pass through the proxy, which otherwise cuts request bodies at 10 MB.
  experimental: { proxyClientMaxBodySize: "50mb" },
};

module.exports = nextConfig;
