import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { price, session } from "@/utils/market";

export interface OutcomePoint {
  ticker: string;
  date: string;
  frozen: string;
  actual: number;
  predicted: number;
}

export default function ForecastOutcomesChart({ points, currency, label }: {
  points: OutcomePoint[]; currency: string; label: string;
}) {
  const data = points.map((row) => ({ ...row, label: `${row.ticker} / ${session(row.date)}` }));
  return <figure className="outcomes-figure" aria-label={`Matched forecast prices for ${label}`}>
    <figcaption>{label} / {currency}</figcaption>
    <div className="stock-chart">
      <ResponsiveContainer width="100%" height={Math.max(145, 52 * points.length + 65)}>
        <BarChart data={data} layout="vertical" accessibilityLayer>
          <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
          <XAxis type="number" stroke="var(--muted-foreground)" tickCount={4} />
          <YAxis type="category" dataKey="ticker" width={76} stroke="var(--muted-foreground)" />
          <Tooltip labelFormatter={(_, payload) => {
            const row = payload[0]?.payload as (OutcomePoint & { label: string }) | undefined;
            return row ? `${row.label} / Frozen ${row.frozen}` : "";
          }} formatter={(value) => price(Number(value), currency)}
            cursor={{ fill: "var(--surface-alt)" }}
            contentStyle={{ background: "var(--surface)", color: "var(--foreground)", borderColor: "var(--border)" }}
            itemStyle={{ color: "var(--foreground)" }} />
          <Legend />
          <Bar name="Actual close" dataKey="actual" fill="var(--series-0)" isAnimationActive={false} />
          <Bar name="Predicted close" dataKey="predicted" fill="var(--series-1)" isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  </figure>;
}
