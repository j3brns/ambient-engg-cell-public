// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import process from "node:process";
import { fileURLToPath } from "node:url";
import { defineConfig, Plugin } from "vite";
import react from "@vitejs/plugin-react";

// One timestamp per build/dev-server session preserves cache update detection.
function versionMetadata(): Plugin {
  const epoch = process.env.SOURCE_DATE_EPOCH;
  const timestamp = epoch === undefined ? Date.now() : Number(epoch) * 1000;
  if (
    !Number.isFinite(timestamp) ||
    (epoch !== undefined && !/^\d+$/.test(epoch))
  ) {
    throw new Error(
      "SOURCE_DATE_EPOCH must be a non-negative integer in seconds"
    );
  }
  let gitCommit = process.env.GITHUB_SHA || process.env.GIT_COMMIT;
  if (!gitCommit) {
    try {
      gitCommit = execFileSync("git", ["rev-parse", "HEAD"], {
        cwd: fileURLToPath(new URL(".", import.meta.url)),
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
      }).trim();
    } catch {
      // Exported source archives may not include Git metadata.
      gitCommit = "unknown";
    }
  }
  const { version } = JSON.parse(
    readFileSync(new URL("./package.json", import.meta.url), "utf8")
  );
  const source = JSON.stringify(
    {
      version,
      buildTime: new Date(timestamp).toISOString(),
      hash: timestamp.toString(),
      gitCommit,
    },
    null,
    2
  );
  return {
    name: "version-metadata",
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "version.json", source });
    },
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        if (request.url?.split("?")[0] !== "/version.json") return next();
        response.setHeader("Content-Type", "application/json");
        response.setHeader("Cache-Control", "no-store");
        response.end(source);
      });
    },
  };
}

// https://vitejs.dev/config/
export default defineConfig({
  root: fileURLToPath(new URL(".", import.meta.url)),
  plugins: [react(), versionMetadata()],
  resolve: {
    alias: {
      "@styles": fileURLToPath(new URL("./src/styles", import.meta.url)),
    },
  },
  server: {
    port: 3000,
  },
  build: {
    // Ensure file names include content hash for cache busting
    rollupOptions: {
      output: {
        // Add content hash to chunk names for better cache busting
        chunkFileNames: "assets/[name]-[hash].js",
        entryFileNames: "assets/[name]-[hash].js",
        assetFileNames: "assets/[name]-[hash].[ext]",
      },
    },
  },
});
