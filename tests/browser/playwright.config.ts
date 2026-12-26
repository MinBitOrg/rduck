import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: ".",
  timeout: 30_000,
  workers: 1, // the tests share one project
  use: {
    locale: "en-IE",
    launchOptions: { executablePath: process.env.CHROMIUM },
    screenshot: "only-on-failure",
  },
});
