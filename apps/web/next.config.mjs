import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  transpilePackages: ["@vyaparsarthii/types"],
  // Only for the Docker image: standalone output needs symlinks, which often fail on Windows.
  ...(process.env.NEXT_STANDALONE
    ? { output: "standalone", experimental: { outputFileTracingRoot: path.join(here, "../..") } }
    : {}),
};

export default nextConfig;
