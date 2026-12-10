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
    const dates = overview.market_series.flatMap((series) => series.points.map((point) => point.trading_date));
    const last = new Intl.DateTimeFormat("en-GB", {
      day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
    }).format(new Date(dates.sort().at(-1)!));
    await expect(page.getByRole("region", { name: "Market Performance" })).toContainText(last);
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
  await page.route("**/src/main.tsx*", (route) => route.abort());
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("#root")).toBeEmpty();
  await expect(page.locator("html")).toHaveCSS("background-color", "rgb(241, 245, 249)");
  await page.unroute("**/src/main.tsx*");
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

test("opens each Phase 9B route and preserves exchange filters with browser history", async ({ page }) => {
  await page.goto("/");
  const exchange = page.getByLabel("Exchange", { exact: true });
  await expect(exchange).toHaveValue("all");
  await page.getByRole("region", { name: "Sentiment Heatmap" }).getByRole("link", { name: /Tencent, 0700.HK/ }).click();
  await expect(page.getByRole("heading", { name: "Tencent", exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Stock", exact: true }).selectOption("005930.KS");
  await expect(page).toHaveURL(/\/stocks\/005930\.KS$/);
  await expect(page.getByRole("heading", { name: "Samsung Electronics", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Supporting news" })).toBeVisible();

  await page.getByRole("link", { name: "Market Explorer", exact: true }).click();
  const explorer = page.getByRole("table", { name: "Tracked stocks" });
  await expect(explorer.getByRole("row")).toHaveCount(11);
  await page.getByLabel("Rank by").selectOption("mentions");
  await expect(page.getByText("Total saved news mentions plus social posts, highest first.")).toBeVisible();
  await page.getByLabel("Rank by").selectOption("sentiment");
  await expect(explorer.getByRole("columnheader", { name: "News sentiment" })).toHaveAttribute("aria-sort", "descending");
  await page.getByLabel("Rank by").selectOption("direction");
  await expect(explorer.getByRole("columnheader", { name: "Predicted direction" })).toHaveAttribute("aria-sort", "descending");
  await exchange.selectOption("HKEX");
  await expect(explorer.getByRole("row")).toHaveCount(6);
  await exchange.selectOption("KRX");
  await expect(explorer.getByRole("link", { name: "Samsung Electronics" })).toBeVisible();
  await page.goBack();
  await expect(exchange).toHaveValue("HKEX");
  await expect(explorer.getByRole("link", { name: "Tencent" })).toBeVisible();
  await page.goForward();
  await expect(exchange).toHaveValue("KRX");
  await page.getByRole("searchbox", { name: "Search tracked stocks" }).fill("Kia");
  await expect(explorer.getByRole("row")).toHaveCount(2);
  await explorer.getByRole("row", { name: /Kia/ }).getByText("000270.KS").click();
  await expect(page.getByRole("heading", { name: "Kia", exact: true })).toBeVisible();
  await page.goBack();

  await page.getByRole("link", { name: "Sentiment Intelligence", exact: true }).click();
  await expect(exchange).toHaveValue("KRX");
  await expect(page.getByRole("table", { name: "Sentiment ranking" }).getByRole("row")).toHaveCount(6);
  await page.getByLabel("Rank source").selectOption("social");
  await expect(page.getByRole("heading", { name: "Article evidence" })).toBeVisible();
  const article = page.locator(".article-list a").first();
  if (await article.count()) {
    await expect(article).toHaveAttribute("href", /^https?:\/\//);
    await expect(article).toHaveAttribute("rel", "noopener noreferrer");
  }

  await page.getByRole("link", { name: "Price Forecasts", exact: true }).click();
  await expect(exchange).toHaveValue("KRX");
  await expect(page.getByRole("heading", { name: "Historical holdout forecasts" })).toBeVisible();
  await page.getByLabel("Forecast view").selectOption("prospective");
  await expect(page.getByLabel("Forecast view")).toHaveValue("prospective");

  await page.getByRole("link", { name: "Model Performance", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Model comparison and validation" })).toBeVisible();
  await page.getByRole("combobox", { name: "Stock", exact: true }).selectOption("005930.KS");
  await expect(page.getByRole("heading", { name: "Holdout evaluation by stock" })).toBeVisible();

  await page.getByRole("link", { name: "Data Sources", exact: true }).click();
  const providers = page.getByRole("region", { name: "Providers" });
  for (const provider of ["Yahoo Finance", "Apify", "Exa", "Gemini"]) {
    await expect(providers.getByRole("heading", { name: provider })).toBeVisible();
  }
});

test("keeps missing scores distinct from neutral and displays empty forecast evidence", async ({ page }) => {
  await page.route("**/api/sentiment*", async (route) => {
    const response = await route.fetch();
    const rows = await response.json();
    await route.fulfill({ response, json: rows.map((row: { coverage: object }) => ({
      ...row, news: null, social: null, coverage: {
        ...row.coverage, news_mentions: 0, social_mentions: 0, news_scored: 0, social_scored: 0,
        aligned_news_rows: 0, aligned_social_rows: 0,
      },
    })) });
  });
  await page.route("**/api/stocks/*/news?*", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/forecasts?*", (route) => route.fulfill({ json: [] }));
  await page.goto("/sentiment?exchange=KRX");
  const distribution = page.getByRole("table", { name: "Sentiment distribution" });
  const social = distribution.getByRole("row", { name: /^social\b/i });
  await expect(social.getByRole("cell")).toHaveText(["0", "0", "0", "5"]);
  await expect(page.getByText("No collected posts")).toBeVisible();
  await expect(page.getByText("No news articles have been saved for this stock.")).toBeVisible();
  await page.getByRole("link", { name: "Price Forecasts", exact: true }).click();
  await expect(page.getByText("No saved forecasts match this view.")).toBeVisible();
});

test("keeps detailed pages within phone and tablet viewports in Dark and System themes", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/markets");
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  const routes = [
    ["Market Explorer", "Tracked stocks"],
    ["Stock Analysis", "Stock Analysis"],
    ["Sentiment Intelligence", "Sentiment ranking"],
    ["Price Forecasts", "Saved forecast ledger"],
    ["Model Performance", "Model comparison and validation"],
    ["Data Sources", "Providers"],
  ];
  for (const [link, heading] of routes) {
    await page.getByRole("link", { name: link, exact: true }).click();
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  }
  await page.setViewportSize({ width: 820, height: 1024 });
  await page.emulateMedia({ colorScheme: "light" });
  await page.getByLabel("Theme", { exact: true }).selectOption("system");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(820);
});
