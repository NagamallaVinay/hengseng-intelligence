import { useState } from "react";
import { Link } from "react-router-dom";
import { ArticleEvidence, DataTable, SentimentPill, StockPicker, SummaryCard } from "@/components/research";
import { ErrorState, Loading } from "@/components/states";
import { useSentiment, useStocks } from "@/hooks/use-research";
import { divergingBar } from "@/utils/charts";
import { useExchange } from "@/layouts/app-layout";

const labels = ["positive", "negative", "neutral", "unavailable"] as const;

export function SentimentIntelligence() {
  const exchange = useExchange();
  const sentiment = useSentiment(exchange);
  const universe = useStocks();
  const [source, setSource] = useState<"news" | "social">("news");
  const [selected, setSelected] = useState<string>();
  const stocks = (universe.data ?? []).filter((stock) => exchange === "all" || stock.exchange === exchange);
  const ticker = stocks.some((stock) => stock.ticker === selected) ? selected : stocks[0]?.ticker;
  const rows = [...(sentiment.data ?? [])].sort((first, second) => {
    const a = first[source]?.score;
    const b = second[source]?.score;
    if (a == null || b == null) return Number(a == null) - Number(b == null) || first.ticker.localeCompare(second.ticker);
    return b - a || first.ticker.localeCompare(second.ticker);
  });
  const count = (field: "news_mentions" | "social_mentions" | "news_scored" | "social_scored") =>
    rows.reduce((total, row) => total + row.coverage[field], 0);
  const aligned = (field: "aligned_news_rows" | "aligned_social_rows") => rows.every((row) => row.coverage[field] != null)
    ? rows.reduce((total, row) => total + (row.coverage[field] ?? 0), 0) : "Unavailable";

  return <div className="page">
    <div className="page-heading"><h1>Sentiment Intelligence</h1>
      <p>Saved news and social evidence by exchange</p></div>
    {(sentiment.isPending || universe.isPending) && <Loading label="Loading sentiment coverage" />}
    {sentiment.isError && <ErrorState retry={() => void sentiment.refetch()} />}
    {universe.isError && <ErrorState retry={() => void universe.refetch()} message="The tracked universe could not be loaded." />}
    {sentiment.data && universe.data && (rows.length ? <>
      <section className="kpis" aria-label="Sentiment coverage">
        <SummaryCard label="News scored" value={`${count("news_scored")} / ${count("news_mentions")}`} detail="Scored / saved articles" />
        <SummaryCard label="Social scored" value={`${count("social_scored")} / ${count("social_mentions")}`}
          detail={count("social_mentions") ? "Scored / saved posts" : "No collected posts"} />
        <SummaryCard label="Aligned news rows" value={aligned("aligned_news_rows")} detail="Labeled training rows" />
        <SummaryCard label="Aligned social rows" value={aligned("aligned_social_rows")} detail="Labeled training rows" />
      </section>
      <section className="panel" aria-labelledby="sentiment-distribution">
        <div className="panel-header"><div><h2 id="sentiment-distribution">Sentiment distribution</h2>
          <p>One latest saved score per asset and source</p></div></div>
        <div className="distribution-grid">
          {(["news", "social"] as const).map((kind) => {
            const buckets = labels.map((label) => ({
              label, total: rows.filter((row) => (row[kind]?.label ?? "unavailable") === label).length,
            }));
            return <div key={kind} className="distribution-card">
              <h3>{kind === "news" ? "News distribution" : "Social distribution"}</h3>
              {kind === "social" && count("social_mentions") === 0
                ? <p className="muted">Social sentiment is unavailable because no posts have been collected.</p>
                : <>
                  <p className="muted">Share of {rows.length} tracked assets</p>
                  <div className="stacked-track" aria-hidden="true">{buckets.map(({ label, total }) =>
                    <i key={label} data-mood={label} style={{ flex: total }} />)}</div>
                  <ul className="distribution-key">{buckets.map(({ label, total }) => <li key={label}>
                    <i data-mood={label} aria-hidden="true" /><span className="capitalize">{label}</span>
                    <strong>{total} / {rows.length} ({(100 * total / rows.length).toFixed(1)}%)</strong>
                  </li>)}</ul>
                </>}
            </div>;
          })}
          <div className="distribution-card">
            <h3>News article coverage</h3>
            {count("news_mentions") > 0 ? <>
              <p className="muted">{count("news_mentions")} saved articles across selected assets</p>
              <div className="stacked-track" aria-hidden="true">
                <i data-mood="positive" style={{ flex: count("news_scored") }} />
                <i data-mood="unavailable" style={{ flex: count("news_mentions") - count("news_scored") }} />
              </div>
              <p>{count("news_scored")} scored / {count("news_mentions") - count("news_scored")} unscored</p>
            </> : <p className="muted">No saved articles in this selection.</p>}
          </div>
        </div>
        <DataTable label="Sentiment distribution" columns={["Source", "Positive", "Negative", "Neutral", "Unavailable"]}>
          {(["news", "social"] as const).map((kind) => <tr key={kind}>
            <th scope="row" className="capitalize">{kind}</th>
            {labels.map((label) => <td key={label}>{rows.filter((row) => (row[kind]?.label ?? "unavailable") === label).length}</td>)}
          </tr>)}
        </DataTable>
        <p className="table-note">Publication, collection and scoring must all precede the relevant cutoff for a score to qualify as a historical input.
          The saved article pilot provides context, with limited historical coverage. Social coverage depends on permitted source collection.</p>
      </section>
      <section className="panel" aria-labelledby="sentiment-ranking">
        <div className="panel-header"><div><h2 id="sentiment-ranking">Sentiment ranking</h2>
          <p>Latest score descending, with unavailable scores last</p></div></div>
        <div className="research-controls">
          <label>Rank source <select aria-label="Rank source" value={source} onChange={(event) => setSource(event.target.value === "social" ? "social" : "news")}>
            <option value="news">News</option><option value="social">Social</option>
          </select></label>
        </div>
        {rows.some((row) => row[source] != null) && (source === "news" || count("social_mentions") > 0)
          ? <figure className="sentiment-ranking-figure" aria-label="Diverging asset sentiment scores">
            <div className="sentiment-chart-axis" aria-hidden="true"><span>&minus;1</span><span>0</span><span>+1</span></div>
            <ol className="sentiment-bars">
              {rows.flatMap((row) => {
                const score = row[source];
                const stock = stocks.find((item) => item.ticker === row.ticker);
                if (!score) return [];
                return [<li key={row.ticker}>
                  <Link to={`/stocks/${row.ticker}`} className="stock-link">{stock?.name ?? row.ticker}</Link>
                  <div className="rank-track" aria-hidden="true">
                    <i data-mood={score.score > 0 ? "positive" : score.score < 0 ? "negative" : "neutral"}
                      style={divergingBar(score.score)} />
                  </div>
                  <strong>{score.score > 0 ? "+" : ""}{score.score}</strong>
                </li>];
              })}
            </ol>
          </figure>
          : <p className="table-note">No scored {source === "social" ? "social evidence" : "news evidence"} to chart for this selection.</p>}
        <DataTable label="Sentiment ranking" columns={["Company", "Exchange", "News score", "Social score", "News scored / saved", "Social scored / saved"]}>
          {rows.map((row) => {
            const stock = stocks.find((item) => item.ticker === row.ticker);
            return <tr key={row.ticker}><th scope="row">
              <Link to={`/stocks/${row.ticker}`} className="stock-link">{stock?.name ?? row.ticker}</Link>
              {stock && <small>{row.ticker}</small>}
            </th><td>{stock?.exchange ?? "Unavailable"}</td>
              <td><SentimentPill value={row.news} /></td><td><SentimentPill value={row.social} /></td>
              <td>{row.coverage.news_scored} / {row.coverage.news_mentions}</td>
              <td>{row.coverage.social_scored} / {row.coverage.social_mentions}</td>
            </tr>;
          })}
        </DataTable>
      </section>
      {ticker && <section className="panel" aria-labelledby="sentiment-evidence">
        <div className="panel-header"><h2 id="sentiment-evidence">Article evidence</h2></div>
        <div className="research-controls"><StockPicker stocks={stocks} ticker={ticker} onChange={setSelected} /></div>
        <ArticleEvidence ticker={ticker} />
      </section>}
    </> : <p className="panel empty-state">No tracked assets match this exchange.</p>)}
  </div>;
}
