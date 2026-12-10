import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { HoldoutPoint } from "@/types/api";
import { price, session } from "@/utils/market";

export default function HoldoutChart({ points, currency }: { points: HoldoutPoint[]; currency: string }) {
  return <div className="stock-chart" role="figure" aria-label="Actual and predicted historical holdout closes">
    <ResponsiveContainer width="100%" height={250}>
      <LineChart data={points} accessibilityLayer>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="trading_date" stroke="var(--muted-foreground)" minTickGap={25}
          tickFormatter={(value: string) => session(value).split(" ").slice(0, 2).join(" ")} />
        <YAxis stroke="var(--muted-foreground)" domain={["auto", "auto"]} width={68} />
        <Tooltip labelFormatter={(value) => `Source session ${session(String(value))}`}
          formatter={(value) => price(Number(value), currency)}
          contentStyle={{ background: "var(--surface)", color: "var(--foreground)", borderColor: "var(--border)" }}
          itemStyle={{ color: "var(--foreground)" }} />
        <Legend />
        <Line name="Actual next close" dataKey="target_next_close" stroke="var(--series-0)" strokeWidth={2}
          dot={false} isAnimationActive={false} />
        <Line name="Predicted next close" dataKey="predicted_close" stroke="var(--series-1)" strokeWidth={2}
          strokeDasharray="5 3" dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  </div>;
}
