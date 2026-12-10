import { CircleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

export function Loading({ label = "Loading saved market data" }: { label?: string }) {
  return <div className="loading" role="status" aria-label={label}>
    <div className="loading-cards">{[1, 2, 3, 4].map((key) => <div key={key} className="skeleton" />)}</div>
    <div className="skeleton loading-chart" />
    <div className="skeleton loading-table" />
  </div>;
}

export function ErrorState({ retry, message = "The dashboard could not load saved data from the local API." }:
  { retry: () => void; message?: string }) {
  return <div role="alert" className="panel empty-state">
    <CircleAlert size={23} aria-hidden="true" />
    <strong>Data unavailable</strong>
    <p>{message}</p>
    <Button onClick={retry}>Retry</Button>
  </div>;
}
