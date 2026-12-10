import type { DataSources, ExchangeFilter, History, Overview, Stock } from "@/types/api";

const base = "http://127.0.0.1:8000/api";

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(status === 404 ? "This stock is outside the tracked universe." : "The local API returned an error.");
  }
}

async function request<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(base + path, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]),
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

export const api = {
  overview: (exchange: ExchangeFilter, signal: AbortSignal) =>
    request<Overview>(`/overview${exchange === "all" ? "" : `?exchange=${exchange}`}`, signal),
  stocks: (signal: AbortSignal) => request<Stock[]>("/stocks", signal),
  stock: (ticker: string, signal: AbortSignal) =>
    request<Stock>(`/stocks/${encodeURIComponent(ticker)}`, signal),
  history: (ticker: string, signal: AbortSignal) =>
    request<History>(`/stocks/${encodeURIComponent(ticker)}/history?limit=35`, signal),
  dataSources: (signal: AbortSignal) => request<DataSources>("/data-sources", signal),
};
