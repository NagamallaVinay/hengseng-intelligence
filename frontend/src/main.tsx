import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "@/components/theme-provider";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppLayout } from "@/layouts/app-layout";
import { MarketOverview } from "@/pages/overview";
import { DataSources, MarketExplorer, PageFoundation, StockAnalysis } from "@/pages/foundations";
import "@/styles/app.css";

const query = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: false } },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <TooltipProvider delayDuration={300}>
        <QueryClientProvider client={query}>
          <BrowserRouter>
            <Routes>
              <Route element={<AppLayout />}>
                <Route index element={<MarketOverview />} />
                <Route path="markets" element={<MarketExplorer />} />
                <Route path="stocks/:ticker?" element={<StockAnalysis />} />
                <Route path="sentiment" element={<PageFoundation title="Sentiment Intelligence"
                  description="The overview heatmap shows saved news scores. Expanded sentiment analysis follows in a later phase." />} />
                <Route path="forecasts" element={<PageFoundation title="Price Forecasts"
                  description="Saved forecasts are available in the watchlist and stock detail. The dedicated forecast view follows in a later phase." />} />
                <Route path="models" element={<PageFoundation title="Model Performance"
                  description="The local API exposes model evaluation results. The dedicated evaluation view follows in a later phase." />} />
                <Route path="sources" element={<DataSources />} />
                <Route path="*" element={<PageFoundation title="Page unavailable" description="This address does not match a dashboard page." />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </QueryClientProvider>
      </TooltipProvider>
    </ThemeProvider>
  </StrictMode>,
);
