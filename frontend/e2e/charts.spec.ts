import { expect, test } from "@playwright/test";
import type { History, ModelPerformance, Overview, StockSentiment } from "../src/types/api";

test("market series, range, crosshair and viewport controls work with exchange filters", async ({ page }) => {
  const loadOverview = page.waitForResponse((response) => response.url().endsWith("/api/overview"));
  await page.goto("/");
  const response = await loadOverview;
  expect(response.ok()).toBe(true);
  const overview = await response.json() as Overview;
  test.skip(overview.market_series.length === 0, "Requires local historical price artifacts.");
  await expect(page.getByRole("heading", { name: "News sentiment coverage" })).toBeVisible();
  const market = page.getByRole("region", { name: "Market Performance" });
  const legend = market.getByRole("group", { name: "Chart series" });
  const tencent = legend.getByRole("button", { name: "Show 0700.HK series" });
  await expect(tencent).toContainText("Tencent");
  await tencent.press("Enter");
  await expect(tencent).toHaveAttribute("aria-pressed", "false");
  await market.getByRole("button", { name: "Clear Selection" }).click();
  await expect(market.getByText("Select stocks to display their performance.")).toBeVisible();
  await market.getByRole("button", { name: "Select All" }).click();
  await expect(tencent).toHaveAttribute("aria-pressed", "true");
  const viewport = market.getByLabel("Visible chart dates");
  await expect(viewport).toBeVisible();
  const original = await viewport.textContent();
  await market.getByRole("button", { name: "Zoom in" }).press("Enter");
  await expect(viewport).not.toHaveText(original!);
  const zoomed = await viewport.textContent();
  await market.getByRole("button", { name: "Pan left" }).click();
  await expect(viewport).not.toHaveText(zoomed!);
  await market.getByRole("button", { name: "Reset view" }).click();
  await expect(viewport).toHaveText(original!);
  const readout = market.getByLabel("Market chart values");
  const latest = await readout.textContent();
  const figure = market.getByRole("figure");
  await figure.hover({ position: { x: 110, y: 90 } });
  await expect(readout).not.toHaveText(latest!);
  await expect(readout.getByText(/HKD|KRW/).first()).toBeVisible();
  await market.getByRole("button", { name: "5D", exact: true }).click();
  await expect(market.getByRole("button", { name: "5D", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByLabel("Exchange", { exact: true }).selectOption("KRX");
  await expect(legend.getByRole("button")).toHaveCount(5);
  await expect(tencent).toHaveCount(0);
  await expect(market.getByRole("button", { name: "5D", exact: true })).toHaveAttribute("aria-pressed", "true");
  const tooltip = page.getByRole("region", { name: "Sentiment Heatmap" }).getByRole("link").first();
  await tooltip.focus();
  await expect(page.getByRole("tooltip")).toContainText("saved articles");
});

test("stock history switches chart type and date range and labels saved levels by date", async ({ page }) => {
  const loadHistory = page.waitForResponse((response) => response.url().includes("/stocks/0700.HK/history"));
  await page.goto("/stocks/0700.HK");
  const response = await loadHistory;
  expect(response.ok()).toBe(true);
  const bars = (await response.json() as History).bars;
  test.skip(bars.length === 0, "Requires local historical price artifacts.");
  const history = page.getByRole("region", { name: "Completed closing prices" });
  await expect(history.getByRole("figure", { name: "Stock closing price chart" })).toBeVisible();
  await history.getByRole("button", { name: "All", exact: true }).click();
  const summary = history.getByLabel("Displayed price history");
  const full = await summary.textContent();
  await history.getByRole("button", { name: "1M", exact: true }).click();
  await expect(summary).not.toHaveText(full!);
  await history.getByRole("button", { name: "Candlesticks" }).click();
  await expect(history.getByRole("figure", { name: "Stock candlestick chart" })).toBeVisible();
  await expect(history.getByLabel("Stock chart values")).toContainText("Open");
  await history.getByRole("checkbox", { name: "Saved support and resistance" }).check();
  await expect(history.getByText(/calculated as of/)).toBeVisible();
  await history.getByRole("checkbox", { name: "Saved support and resistance" }).uncheck();
  await expect(history.getByText(/calculated as of/)).toHaveCount(0);
  await history.getByRole("button", { name: "Line", exact: true }).click();
  await expect(history.getByRole("figure", { name: "Stock closing price chart" })).toBeVisible();
});

test("close-only histories keep the line chart and disable candlesticks", async ({ page }) => {
  await page.route("**/api/stocks/*/history?*", async (route) => {
    const response = await route.fetch();
    const data = await response.json() as History;
    await route.fulfill({ response, json: { ...data, bars: data.bars.map((bar) => ({
      ...bar, open: null, high: null, low: null,
    })) } });
  });
  const loadHistory = page.waitForResponse((response) => response.url().includes("/stocks/0700.HK/history"));
  await page.goto("/stocks/0700.HK");
  const response = await loadHistory;
  expect(response.ok()).toBe(true);
  test.skip((await response.json() as History).bars.length === 0, "Requires local historical price artifacts.");
  await expect(page.getByRole("figure", { name: "Stock closing price chart" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Candlesticks" })).toBeDisabled();
  await expect(page.getByText("Complete OHLC bars are unavailable for this range.")).toBeVisible();
});

test("forecast timing, outcome and stock filters use matched closes only", async ({ page }) => {
  const data = page.waitForResponse((response) => response.url().includes("/api/forecasts?"));
  await page.goto("/forecasts");
  const response = await data;
  expect(response.ok()).toBe(true);
  const rows: { timing: string; actual_close: number | null; outcome_status: string }[] = await response.json();
  test.skip(rows.length === 0, "Requires local frozen forecast artifacts.");
  const ledger = page.getByRole("table", { name: "Saved forecast ledger" });
  await expect(ledger.getByText(/Retrospective \/ after target close/)).toBeVisible();
  await page.getByLabel("Forecast view").selectOption("prospective");
  await expect(ledger.getByText(/Prospective \/ before target open/)).toBeVisible();
  for (const [filter, label] of [["prospective", "Prospective"], ["after_target_open_nonprospective", "After target open"]]) {
    await page.getByLabel("Forecast view").selectOption(filter);
    const matches = rows.filter((row) => row.timing === filter
      && row.outcome_status === "matched_completed_close" && row.actual_close !== null);
    const chart = page.getByRole("figure", { name: new RegExp(`Matched forecast prices for ${label}`) });
    if (matches.length) {
      await expect(chart).toBeVisible();
      await expect(ledger.getByText("Evaluated", { exact: true })).toHaveCount(matches.length);
    } else {
      await expect(chart).toHaveCount(0);
      await expect(page.getByText("No matched forecast outcomes for this selection.")).toBeVisible();
    }
  }
  await page.getByLabel("Forecast view").selectOption("retrospective_after_target_close");
  await page.getByLabel("Evaluation", { exact: true }).selectOption("matched_completed_close");
  await page.getByLabel("Ledger stock").selectOption("005930.KS");
  await expect(ledger.getByRole("link", { name: "Samsung Electronics" })).toBeVisible();
  await expect(ledger.getByRole("link", { name: "SK Hynix" })).toHaveCount(0);
  await expect(page.getByRole("figure", { name: /Matched forecast prices for Retrospective/ })).toBeVisible();
});

test("sentiment and model charts adapt to System, Dark and mobile widths", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });
  const loadSentiment = page.waitForResponse((response) => response.url().endsWith("/api/sentiment"));
  await page.goto("/sentiment");
  const sentimentResponse = await loadSentiment;
  expect(sentimentResponse.ok()).toBe(true);
  const sentiment = await sentimentResponse.json() as StockSentiment[];
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const ranking = page.getByRole("figure", { name: "Diverging asset sentiment scores" });
  if (sentiment.some((row) => row.ticker === "0700.HK" && row.news !== null)) {
    await expect(ranking.getByRole("link", { name: "Tencent" })).toBeVisible();
  } else if (sentiment.every((row) => row.news === null)) {
    await expect(ranking).toHaveCount(0);
  }
  await expect(page.getByText("Social sentiment is unavailable because no posts have been collected.")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  const loadModels = page.waitForResponse((response) => response.url().includes("/api/model-performance?"));
  await page.getByRole("link", { name: "Model Performance", exact: true }).click();
  const modelsResponse = await loadModels;
  expect(modelsResponse.ok()).toBe(true);
  const models = await modelsResponse.json() as ModelPerformance;
  const baseline = models.metrics.find((row) => row.scope === "ticker_macro" && row.model === "naive");
  if (baseline?.direction_accuracy_pct != null) {
    const accuracy = baseline.direction_accuracy_pct.toLocaleString("en", { maximumFractionDigits: 3 });
    await expect(page.getByRole("figure", { name: "Directional accuracy" })).toContainText(`${accuracy}%`);
  }
  if (models.holdout.some((row) => row.model === "ridge")) {
    await expect(page.getByRole("figure", { name: "Historical holdout absolute prediction error" })).toBeVisible();
    await page.getByRole("combobox", { name: "Model", exact: true }).selectOption("ridge");
    const ranges = page.getByRole("group", { name: "Holdout history range" });
    await ranges.getByRole("button", { name: "1M", exact: true }).click();
    await expect(ranges.getByRole("button", { name: "1M", exact: true })).toHaveAttribute("aria-pressed", "true");
  } else if (!models.holdout.length) {
    await expect(page.getByText("No saved holdout predictions are available for this stock.")).toBeVisible();
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByLabel("Theme", { exact: true }).selectOption("light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.setViewportSize({ width: 820, height: 1024 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(820);
});
