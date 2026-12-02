/** @type {import('next').NextConfig} */
const nextConfig = {
  // Do not generate AGENTS.md / CLAUDE.md into the project on `next dev`.
  agentRules: false,
  // Uploads pass through the proxy, which otherwise cuts request bodies at 10 MB
  // and gives up after 30 s; reading and outlining a long file takes longer.
  experimental: { proxyClientMaxBodySize: "50mb", proxyTimeout: 300_000 },
};

module.exports = nextConfig;
