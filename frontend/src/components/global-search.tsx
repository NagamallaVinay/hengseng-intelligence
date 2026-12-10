import { Search } from "lucide-react";
import { useId, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useStocks } from "@/hooks/use-research";
import { filterStocks } from "@/utils/market";

export function GlobalSearch() {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const searchId = useId();
  const navigate = useNavigate();
  const stocks = useStocks();
  const results = filterStocks(stocks.data ?? [], query).slice(0, 6);
  const show = open && query.trim().length > 0;

  function close() {
    setQuery("");
    setOpen(false);
  }

  return (
    <form className="global-search" role="search" aria-label="Global stock search"
      onFocus={() => setOpen(true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          document.getElementById(searchId)?.focus();
          setOpen(false);
        }
        if (event.key === "ArrowDown" && event.target instanceof HTMLInputElement && show) {
          event.preventDefault();
          event.currentTarget.querySelector<HTMLElement>("a, button")?.focus();
        }
      }}
      onSubmit={(event) => {
        event.preventDefault();
        if (results[0] && query.trim()) {
          navigate(`/stocks/${results[0].ticker}`);
          close();
        }
      }}
    >
      <Search size={17} aria-hidden="true" />
      <input id={searchId} type="search" autoComplete="off" aria-label="Search stocks globally"
        placeholder="Search ticker or company" value={query}
        onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
      />
      {show && (
        <div className="search-popover" role="group" aria-label="Matching stocks">
          {stocks.isPending && <p role="status">Loading stocks…</p>}
          {stocks.isError && <div className="search-error">Search is unavailable.
            <Button size="compact" onClick={() => void stocks.refetch()}>Retry</Button>
          </div>}
          {stocks.isSuccess && results.length === 0 && <p role="status">No matching stocks.</p>}
          {results.map((stock) => (
            <Link key={stock.ticker} to={`/stocks/${stock.ticker}`} onClick={close}>
              <span>{stock.name}</span><small>{stock.ticker} · {stock.exchange}</small>
            </Link>
          ))}
        </div>
      )}
    </form>
  );
}
