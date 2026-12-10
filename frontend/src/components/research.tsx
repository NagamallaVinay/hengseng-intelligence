import type { ReactNode } from "react";
import { useArticles } from "@/hooks/use-research";
import type { Sentiment, Stock } from "@/types/api";
import { signed, utcTime } from "@/utils/market";
import { ErrorState } from "@/components/states";

export function DataTable({ label, columns, children, wrap = false, stickyFirst = false }: {
  label: string; columns: string[]; children: ReactNode; wrap?: boolean; stickyFirst?: boolean;
}) {
  return <div className={`table-scroll${stickyFirst ? " sticky-first" : ""}`} role="region" aria-label={label} tabIndex={0}>
    <table className={wrap ? "status-table" : "research-table"} aria-label={label}>
      <thead><tr>{columns.map((name) => <th scope="col" key={name}>{name}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table>
  </div>;
}

export function StockPicker({ stocks, ticker, onChange }: {
  stocks: Stock[]; ticker?: string; onChange: (ticker: string) => void;
}) {
  return <label>Stock <select aria-label="Stock" value={stocks.some((stock) => stock.ticker === ticker) ? ticker : ""}
    onChange={(event) => onChange(event.target.value)}>
    {!stocks.some((stock) => stock.ticker === ticker) && <option value="" disabled>Select a tracked stock</option>}
    {stocks.map((stock) => <option key={stock.ticker} value={stock.ticker}>{stock.name} ({stock.ticker})</option>)}
  </select></label>;
}

export function SentimentPill({ value }: { value: Sentiment | null }) {
  return <span className="sentiment-pill" data-mood={value?.label ?? "unavailable"}>
    {value ? `${value.label} ${signed(value.score)}` : "Unavailable"}
  </span>;
}

export function ArticleEvidence({ ticker }: { ticker: string }) {
  const articles = useArticles(ticker);
  if (articles.isPending) return <p className="empty-state" role="status">Loading saved articles</p>;
  if (articles.isError) return <ErrorState retry={() => void articles.refetch()} message="Saved articles could not be loaded." />;
  if (!articles.data.length) return <p className="empty-state">No news articles have been saved for this stock.</p>;
  const scored = articles.data.filter((article) => article.sentiment != null).length;
  return <><p className="table-note">{scored} scored of {articles.data.length} displayed articles</p><ul className="article-list">
    {articles.data.map((article) => {
      const safe = /^https?:\/\//i.test(article.url);
      return <li key={article.url}>
        <h3>{safe ? <a className="inline-link" href={article.url} target="_blank" rel="noopener noreferrer">{article.headline}</a>
          : article.headline}</h3>
        <div className="article-meta">
          <span>{article.source ?? "Source unavailable"}</span>
          <span>{utcTime(article.published_at)}</span>
          {article.sentiment ? <SentimentPill value={article.sentiment} /> : <span className="sentiment-pill" data-mood="unavailable">Unscored</span>}
        </div>
      </li>;
    })}
  </ul></>;
}

export function SummaryCard({ label, value, detail }: { label: string; value: ReactNode; detail?: ReactNode }) {
  return <div className="panel kpi"><div><h2>{label}</h2><strong>{value}</strong>
    {detail && <small>{detail}</small>}</div></div>;
}
