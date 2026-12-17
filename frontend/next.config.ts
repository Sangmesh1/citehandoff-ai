import type { NextConfig } from "next";

const config: NextConfig = {
  ...(process.env.NODE_ENV === "development"
    ? {
        // Proxy FastAPI's slashless paths directly while accepting links to /page/.
        skipTrailingSlashRedirect: true,
        async rewrites() {
          return [{ source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" }];
        },
      }
    : { output: "export", trailingSlash: true }),
  devIndicators: false,
};

export default config;
