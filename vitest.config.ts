import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    testTimeout: 10000,
    exclude: ["node_modules/**", "dist/**", "**/.contract-mutants-*/**"],
    restoreMocks: true,
    coverage: {
      reporter: ["text", "lcov"]
    }
  }
});
