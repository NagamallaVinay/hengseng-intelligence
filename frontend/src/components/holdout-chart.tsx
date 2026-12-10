import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { HoldoutPoint } from "@/types/api";
import { price, session, utcTime } from "@/utils/market";

export default function HoldoutChart({ points, currency }: { points: HoldoutPoint[]; currency: string }) {
  const data = points.map((row) => ({ ...row, absoluteError: Math.abs(row.predicted_close - row.target_next_close) }));
  const tooltip = { background: "var(--surface)", color: "var(--foreground)", borderColor: "var(--border)" };
  const labelFor = (value: unknown) => {
    const row = points.find((point) => point.trading_date === value);
    return `Source session ${session(String(value))} / Target available ${utcTime(row?.target_available_at_utc)}`;
  };
  return <><div className="stock-chart" role="figure" aria-label="Actual and predicted historical holdout closes">
    <ResponsiveContainer width="100%" height={250}>
      <LineChart data={data} accessibilityLayer>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="trading_date" stroke="var(--muted-foreground)" minTickGap={25}
          tickFormatter={(value: string) => session(value).split(" ").slice(0, 2).join(" ")} />
        <YAxis stroke="var(--muted-foreground)" domain={["auto", "auto"]} width={68} />
        <Tooltip labelFormatter={labelFor}
          formatter={(value) => price(Number(value), currency)}
          contentStyle={tooltip}
          itemStyle={{ color: "var(--foreground)" }} />
        <Legend />
        <Line name="Actual next close" dataKey="target_next_close" stroke="var(--series-0)" strokeWidth={2}
          dot={false} isAnimationActive={false} />
        <Line name="Predicted next close" dataKey="predicted_close" stroke="var(--series-1)" strokeWidth={2}
          strokeDasharray="5 3" dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  </div>
    <div className="stock-chart" role="figure" aria-label="Historical holdout absolute prediction error">
      <p className="table-note">Absolute prediction error by source session / {currency}</p>
      <ResponsiveContainer width="100%" height={190}>
        <BarChart data={data} accessibilityLayer>
          <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
          <XAxis dataKey="trading_date" stroke="var(--muted-foreground)" minTickGap={25}
            tickFormatter={(value: string) => session(value).split(" ").slice(0, 2).join(" ")} />
          <YAxis stroke="var(--muted-foreground)" width={68} domain={[0, "auto"]} />
          <Tooltip labelFormatter={labelFor} formatter={(value) => price(Number(value), currency)}
            cursor={{ fill: "var(--surface-alt)" }} contentStyle={tooltip} itemStyle={{ color: "var(--foreground)" }} />
          <Bar dataKey="absoluteError" name="Absolute error" fill="var(--series-2)" isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  </>;
}
