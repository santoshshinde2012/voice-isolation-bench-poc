import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:5186";
export default defineConfig({
  testDir: "./e2e",
  use: { baseURL, screenshot: "only-on-failure" },
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 5186 --strictPort",
    url: baseURL,
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1366, height: 820 } } },
    { name: "phone", use: { viewport: { width: 360, height: 800 } } },
  ],
});
