import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { ExchangeFilter } from "@/types/api";

export function useOverview(exchange: ExchangeFilter) {
  return useQuery({ queryKey: ["overview", exchange], queryFn: ({ signal }) => api.overview(exchange, signal) });
}

export function useStocks() {
  return useQuery({ queryKey: ["stocks"], queryFn: ({ signal }) => api.stocks(signal) });
}

export function useStock(ticker: string | undefined) {
  return useQuery({
    queryKey: ["stock", ticker],
    queryFn: ({ signal }) => api.stock(ticker!, signal),
    enabled: Boolean(ticker),
  });
}

export function useHistory(ticker: string | undefined) {
  return useQuery({
    queryKey: ["history", ticker],
    queryFn: ({ signal }) => api.history(ticker!, signal),
    enabled: Boolean(ticker),
  });
}

export function useDataSources() {
  return useQuery({ queryKey: ["data-sources"], queryFn: ({ signal }) => api.dataSources(signal) });
}
