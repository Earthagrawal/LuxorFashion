import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Native/protobuf-heavy SDKs stay as runtime requires on the server.
  serverExternalPackages: ["@hiero-ledger/sdk", "@hiero-ledger/proto", "@x402/hedera"],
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
