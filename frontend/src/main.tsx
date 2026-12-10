import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "@/components/theme-provider";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppLayout } from "@/layouts/app-layout";
import { MarketOverview } from "@/pages/overview";
import { DataSources, MarketExplorer, PageFoundation, StockAnalysis } from "@/pages/foundations";
import { PriceForecasts } from "@/pages/forecasts";
import { ModelPerformance } from "@/pages/models";
import { SentimentIntelligence } from "@/pages/sentiment";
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
                <Route path="sentiment" element={<SentimentIntelligence />} />
                <Route path="forecasts" element={<PriceForecasts />} />
                <Route path="models" element={<ModelPerformance />} />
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
