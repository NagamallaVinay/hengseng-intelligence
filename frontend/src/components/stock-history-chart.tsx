import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Bar } from "@/types/api";
import { price, session } from "@/utils/market";

export default function StockHistoryChart({ points, currency }: { points: Bar[]; currency: string }) {
  return <div className="stock-chart">
    <ResponsiveContainer width="100%" height={250}>
      <LineChart data={points} accessibilityLayer>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="trading_date" stroke="var(--muted-foreground)" minTickGap={25}
          tickFormatter={(value: string) => session(value).split(" ").slice(0, 2).join(" ")} />
        <YAxis stroke="var(--muted-foreground)" domain={["auto", "auto"]} width={68} />
        <Tooltip labelFormatter={(value) => session(String(value))} formatter={(value) => price(Number(value), currency)}
          contentStyle={{ background: "var(--surface)", color: "var(--foreground)", borderColor: "var(--border)" }}
          itemStyle={{ color: "var(--foreground)" }} />
        <Line name="Completed close" type="linear" dataKey="close" stroke="var(--series-0)" strokeWidth={2}
          dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  </div>;
}
