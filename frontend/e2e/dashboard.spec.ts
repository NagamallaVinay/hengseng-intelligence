import { expect, test } from "@playwright/test";
import type { Overview } from "../src/types/api";

test("connects to the local API, filters the market, sorts and opens a stock", async ({ page }) => {
  const overviewResponse = page.waitForResponse((response) => response.url().endsWith("/api/overview"));
  await page.goto("/");
  const response = await overviewResponse;
  expect(response.ok()).toBe(true);
  const overview = await response.json() as Overview;
  await expect(page.getByRole("heading", { name: "Market Overview" })).toBeVisible();
  const table = page.getByRole("table", { name: "Market Watchlist" });
  await expect(table.getByRole("row")).toHaveCount(overview.stocks.length + 1);
  if (overview.market_series.length) {
    const range = page.getByRole("button", { name: "5D", exact: true });
    await range.click();
    await expect(range).toHaveAttribute("aria-pressed", "true");
    const chart = page.getByRole("figure", { name: "Indexed historical closing prices by ticker" });
    await expect(chart.locator("canvas").first()).toBeVisible();
    const series = page.getByRole("button", { name: `Show ${overview.market_series[0].ticker} series` });
    await series.click();
    await expect(series).toHaveAttribute("aria-pressed", "false");
  } else {
    await expect(page.getByText("No completed closes have been saved for this selection.")).toBeVisible();
  }
  const heatmap = page.getByRole("region", { name: "Sentiment Heatmap" });
  await expect(heatmap.getByRole("link")).toHaveCount(overview.stocks.length);
  await page.getByLabel("Exchange", { exact: true }).selectOption("HKEX");
  await expect(table.getByRole("row")).toHaveCount(6);
  await table.getByRole("button", { name: "Ticker" }).click();
  await expect(table.getByRole("columnheader", { name: "Ticker" })).toHaveAttribute("aria-sort", "descending");
  const filter = page.getByRole("searchbox", { name: "Search watchlist" });
  await filter.fill("tencent");
  await expect(table.getByRole("row")).toHaveCount(2);
  await table.getByRole("link", { name: "Tencent" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Tencent", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Stock Analysis", exact: true })).toHaveAttribute("aria-current", "page");
  const search = page.getByRole("searchbox", { name: "Search stocks globally" });
  await search.fill("005930");
  await search.press("ArrowDown");
  await expect(page.getByRole("link", { name: /Samsung Electronics/ })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Samsung Electronics", exact: true })).toBeVisible();
});

test("applies Light, Dark and System before paint and persists each selection", async ({ page }, testInfo) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.route("**/src/main.tsx", (route) => route.abort(), { times: 1 });
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("#root")).toBeEmpty();
  await expect(page.locator("html")).toHaveCSS("background-color", "rgb(241, 245, 249)");
  await page.reload();
  await expect(page.getByRole("heading", { name: "Market Watchlist" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Market Performance" })).toBeVisible();
  const theme = page.getByLabel("Theme", { exact: true });
  const tile = page.getByRole("region", { name: "Sentiment Heatmap" }).getByRole("link").first();
  const lightTile = await tile.evaluate((element) => getComputedStyle(element).backgroundColor);
  await page.screenshot({ path: testInfo.outputPath("overview-light.png"), animations: "disabled" });
  await theme.selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  expect(await tile.evaluate((element) => getComputedStyle(element).backgroundColor)).not.toBe(lightTile);
  await page.reload();
  await expect(theme).toHaveValue("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByRole("heading", { name: "Market Watchlist" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Market Performance" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("overview-dark.png"), animations: "disabled" });

  await page.emulateMedia({ colorScheme: "dark" });
  await theme.selectOption("light");
  await page.reload();
  await expect(theme).toHaveValue("light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await theme.selectOption("system");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(theme).toHaveValue("system");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

test("fits a phone and tablet, and supports keyboard navigation", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
  await expect(page.getByRole("heading", { name: "Market Watchlist" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Market Performance" })).toBeVisible();
  const fitsViewport = () => page.evaluate(() => document.documentElement.scrollWidth === window.innerWidth);
  expect(await fitsViewport()).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("overview-mobile.png"), animations: "disabled" });
  await page.getByRole("button", { name: "Expand sidebar" }).click();
  await expect(page.getByRole("button", { name: "Collapse sidebar" })).toBeVisible();
  await page.getByRole("link", { name: "Market Explorer" }).click();
  await expect(page.getByRole("button", { name: "Expand sidebar" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Market Explorer" })).toBeVisible();
  await page.setViewportSize({ width: 820, height: 1024 });
  await page.getByRole("link", { name: "Market Overview", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Market Watchlist" })).toBeVisible();
  expect(await fitsViewport()).toBe(true);
});

test("reports a local API failure and retries successfully", async ({ page }) => {
  await page.route("http://127.0.0.1:8000/api/overview", (route) => route.abort("failed"));
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Data unavailable");
  await page.unroute("http://127.0.0.1:8000/api/overview");
  await page.getByRole("alert").getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: "Market Watchlist" })).toBeVisible();
});
