import type { NextConfig } from "next";

// In production Caddy sends /api/* to the api service (and adds X-API-Key), so this rewrite never runs there.
// In development it forwards /api/* to `make api-mock` on :8000, keeping NEXT_PUBLIC_API_BASE=/api/v1 same-origin.
const apiOrigin = process.env.API_ORIGIN ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }];
  },
};

export default nextConfig;
