import { Buffer } from "node:buffer";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import demo from "../public/demo/runs/enterprise-demo.json" with { type: "json" };
import catalog from "../public/demo/catalog.json" with { type: "json" };
import { toSummary } from "../src/domain/runSummary";
import type { RunDocument } from "../src/domain/types";

const sample = demo as RunDocument;
const recorded = { ...sample, id: "support", scenario: "call_center", created: "2026-12-10T10:00:00Z" };

// Exercise the real data adapters without using anyone's saved calls or starting a paid run.
async function workspace(page: Page, local = false) {
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const replies = new Map<string, unknown>([
      ["/api/health", { ok: true, mode: "live" }],
      ["/api/catalog", catalog],
      ["/api/runs", [toSummary(recorded), toSummary(sample)]],
      ["/api/runs/support", recorded],
      ["/api/runs/enterprise-demo", sample],
      ["/api/calls", { calls: [] }],
      ["/api/live-agent", { available: false }],
    ]);
    if (local && replies.has(path) && route.request().method() === "GET") {
      return route.fulfill({ json: replies.get(path) });
    }
    return route.fulfill({ status: 404, json: { error: "Unknown benchmark." } });
  });
  await page.goto("/");
  await expect(page.locator(".feature-actions").getByText("Compare audio")).toBeVisible();
}

async function checkLayout(page: Page) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect.soft(result.violations.map(({ id, nodes }) => [id, nodes.map((node) => node.target)]), page.url()).toEqual([]);
}

test("read-only workspace links to the saved audio, exports and every detailed result", async ({ page }) => {
  await workspace(page);
  await expect(page.getByRole("link", { name: "Live test" })).toHaveCount(0);
  await expect(page.locator(".ranking-list li")).toHaveCount(4);
  await checkLayout(page);
  await page.locator(".feature-actions").getByText("View results").click();
  await expect(page.locator("#recommendation-title")).toBeVisible();
  await checkLayout(page);
  await page.locator(".recommendation").getByText("Compare audio").click();
  const players = page.locator(".listen-player audio");
  await expect(players).toHaveCount(2);
  await expect.poll(() => players.evaluateAll((items) => items.every((a) => (a as HTMLAudioElement).duration > 0))).toBe(true);
  await page.getByRole("checkbox", { name: /Keep the same position/ }).check();
  const switched = await players.evaluateAll(async (nodes) => {
    const [raw, processed] = nodes as HTMLAudioElement[];
    raw.currentTime = 0.35;
    raw.muted = processed.muted = true;
    await raw.play();
    await processed.play();
    processed.pause();
    return { paused: raw.paused, time: processed.currentTime };
  });
  expect(switched.paused).toBe(true);
  expect(switched.time).toBeGreaterThanOrEqual(0.3);
  await checkLayout(page);
  await page.getByRole("navigation", { name: "Benchmark results" }).getByText("Downloads").click();
  const download = page.waitForEvent("download");
  await page.locator('a[download="summary.csv"]').click();
  expect((await download).suggestedFilename()).toBe("summary.csv");
  await checkLayout(page);
  await page.locator(".result-nav").getByText("Details").click();
  await page.getByText("View chart data", { exact: true }).click();
  await expect(page.getByRole("region", { name: "Trade-off chart data" })).toBeVisible();
  await checkLayout(page);
  for (const view of ["findings", "table", "telephony", "architecture", "cost", "readiness"]) {
    const link = page.locator(`.detail-groups a[href$="view=${view}"]`);
    await link.locator("xpath=ancestor::details/summary").click();
    await link.click();
    await expect(page).toHaveURL(new RegExp(`view=${view}$`));
    if (view === "readiness") {
      await page.getByText("Latency breakdown", { exact: true }).click();
      const table = page.getByRole("table", { name: "Detailed deployment latency (milliseconds)" });
      await expect(table).toBeVisible();
      expect(await table.locator("td").evaluateAll(cells =>
        cells.every(cell => cell.scrollWidth <= cell.clientWidth + 1)
      )).toBe(true);
    }
    await checkLayout(page);
    await page.getByText("All details", { exact: true }).click();
  }
});

test("filters, history, keyboard help and draft validation work together", async ({ page }) => {
  await workspace(page, true);
  await checkLayout(page);
  await page.getByRole("button", { name: "Workspace guide" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Sort oldest first" }).click();
  await expect(page.locator(".run-library-row").first()).toContainText("Krisp voice isolation demo");
  await page.getByRole("searchbox").fill("call center");
  await expect(page.locator(".run-library-row")).toHaveCount(1);
  await page.locator(".run-library-open").click();
  await expect(page).toHaveURL(/run=support/);
  await page.goBack();
  await expect(page.getByRole("searchbox")).toHaveValue("call center");
  await page.getByRole("combobox").selectOption("phone");
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.locator(".run-library-row")).toHaveCount(2);
  await page.getByRole("main").getByText("New benchmark").click();
  const file = { name: "call.wav", mimeType: "audio/wav", buffer: Buffer.from("fixture") };
  await page.locator("input[type=file]").setInputFiles([file, { ...file, name: "call.flac" }]);
  await expect(page.getByRole("alert")).toContainText("unique name");
  await expect(page.getByText("Run benchmark", { exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Remove call.flac" }).click();
  await expect(page.getByText("Run benchmark", { exact: true })).toBeEnabled();
  await page.getByText("Advanced settings").click();
  await checkLayout(page);
  await page.getByRole("link", { name: "Calls", exact: true }).click();
  await expect(page.getByText("No calls yet")).toBeVisible();
  await checkLayout(page);
  await page.getByText("Start a live test").click();
  await expect(page.getByText("Check again")).toBeVisible();
  await checkLayout(page);
  await page.getByRole("button", { name: "New benchmark" }).click();
  await expect(page.getByRole("button", { name: "Remove call.wav" })).toBeVisible();
});

test("refresh finds new voice workers and keeps the current route until it goes offline", async ({ page }) => {
  await workspace(page, true);
  const raw = "http://127.0.0.1:7862/client/";
  const isolated = "http://127.0.0.1:7864/client/";
  const split = "http://127.0.0.1:7865/client/";
  let modeUrls: Record<string, string> = { raw };
  await page.route("**/api/live-agent", (route) => route.fulfill({
    json: { available: Boolean(Object.keys(modeUrls).length), modeUrls },
  }));
  await page.getByRole("link", { name: "Live test" }).click();
  const refresh = page.getByRole("button", { name: "Refresh routes" });
  const routing = page.getByRole("combobox", { name: "Audio routing" });
  await expect(page.locator(".live-agent-mode")).toHaveText("Raw audio");
  await expect(refresh).toBeEnabled();
  modeUrls = { raw, isolated };
  await refresh.click();
  await expect(routing).toHaveValue("raw");
  await routing.selectOption("isolated");
  modeUrls = { raw, isolated, split };
  await refresh.click();
  await expect(routing.locator("option")).toHaveCount(3);
  await expect(routing).toHaveValue("isolated");
  await checkLayout(page);
  modeUrls = { split };
  await refresh.click();
  await expect(page.locator(".live-agent-mode")).toHaveText("Krisp split path");
  modeUrls = {};
  await refresh.click();
  await expect(page.getByRole("button", { name: "Check again" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Start call" })).toHaveCount(0);
});

test("demo routes fit narrow screens and leaving playback preserves navigation", async ({ page }) => {
  await workspace(page, true);
  const routes = ["Raw audio", "Krisp isolation", "Krisp split path"].map((label, i) => ({
    label, mode: ["raw", "isolated", "split"][i],
    metrics: { turns: 1, falseBargeIns: 0, bystanderWords: 0, clippedWords: 0, turnStartDelayMs: 113 },
    turns: [{ speaker: "caller", text: "Testing", pauseMs: 30000 }],
  }));
  await page.route("**/api/demo-calls", (route) => route.fulfill({
    json: route.request().method() === "GET" ? { routes } : { id: "demo-1" },
  }));
  await page.route("**/api/demo-calls/demo-1/end", (route) => route.fulfill({ status: 204 }));
  await page.getByRole("link", { name: "Live test" }).click();
  await expect(page.locator(".demo-compare table")).toBeVisible();
  await checkLayout(page);
  const cells = page.locator(".demo-compare :is(th,td)");
  expect(await cells.evaluateAll((items) => items.filter((cell) =>
    cell.scrollWidth > cell.clientWidth + 1).map((cell) => cell.textContent))).toEqual([]);
  await page.getByRole("radio", { name: /Raw audio/ }).check();
  await page.getByRole("button", { name: "Play demo call" }).click();
  await expect(page.getByText("End demo call")).toBeVisible();
  const ended = page.waitForResponse("**/api/demo-calls/demo-1/end");
  await page.getByRole("link", { name: "Benchmarks", exact: true }).click();
  await ended;
  await expect(page.getByRole("heading", { name: "Saved benchmarks", exact: false })).toBeVisible();
  await expect(page).toHaveURL("/");
});

test("a failed upload can be retried once with the original draft and opens the new run", async ({ page }) => {
  await workspace(page, true);
  let submissions = 0;
  await page.route("**/api/runs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    submissions++;
    if (submissions === 1) return route.fulfill({ status: 422, json: { error: "Check the recording." } });
    return route.fulfill({ json: { ...recorded, id: "fresh" } });
  });
  await page.getByRole("main").getByText("New benchmark").click();
  await page.locator("input[type=file]").setInputFiles({
    name: "support.wav", mimeType: "audio/wav", buffer: Buffer.from("fixture"),
  });
  await page.getByRole("button", { name: "Run benchmark", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Check the recording.");
  await expect(page.getByRole("button", { name: "Remove support.wav" })).toBeVisible();
  await page.getByRole("button", { name: "Run benchmark", exact: true }).click();
  await expect(page).toHaveURL(/run=fresh/);
  await expect(page.locator("#recommendation-title")).toBeVisible();
  expect(submissions).toBe(2);
});
