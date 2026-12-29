import { Bar, BarChart, CartesianGrid, LineChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartContainer } from "@/components/ui/primitives";
import { rate, utc } from "../overview/model";
import { chartRows, hour, type Analytics, type Filters } from "./model";

export function Trend({ data, filters, bars = false }: { data: Analytics; filters: Filters; bars?: boolean }) {
  const daily = filters.granularity === "day";
  const step = daily ? hour * 24 : hour;
  const start = Math.floor(Date.parse(filters.start + "Z") / step) * step;
  const end = (Math.ceil(Date.parse(filters.end + "Z") / step) - 1) * step;
  const rows = chartRows(data);
  const Chart = bars ? BarChart : LineChart;
  const title = bars ? (daily ? "Daily Occupancy" : "Occupancy by Hour") : "Occupancy Trend";
  return <ChartContainer title={title}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <Chart data={rows} accessibilityLayer title={title + " · UTC period averages"} margin={{ top: 12, right: 20 }}>
        <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="4 5" />
        <XAxis type="number" dataKey="time" domain={[start - step / 2, end + step / 2]} scale="time"
          ticks={rows.filter(r => r.period).map(r => r.time)} interval="preserveStartEnd" minTickGap={22}
          tickFormatter={ms => utc(ms).slice(5, daily ? 10 : 16)} tickLine={false} stroke="var(--muted)" fontSize={11} />
        <YAxis width={44} domain={[0,1]} ticks={[0,.25,.5,.75,1]} tickFormatter={rate}
          axisLine={false} tickLine={false} stroke="var(--muted)" fontSize={11} />
        <Tooltip filterNull={false} cursor={{ stroke: "var(--muted)", fill: "var(--tint)" }}
          content={({ active, payload }) => {
            const row = payload?.[0]?.payload as typeof rows[number] | undefined;
            if (!active || !row) return null;
            const p = row.period;
            return <div className="an-tip">{utc(row.time)}
              {p ? <><strong>Mean {rate(row.mean)}</strong>
                <span>Valid {p.sample_count} / {p.snapshot_count} · Coverage {rate(p.coverage)}</span>
                <span>Min {rate(p.minimum)} · Max {rate(p.maximum)}</span></> : <span>No observations</span>}
            </div>;
          }} />
        {bars ? <Bar dataKey="mean" maxBarSize={32} radius={[4,4,0,0]} isAnimationActive={false} /> :
          <Line dataKey="mean" type="linear" stroke="var(--cyan)" strokeWidth={2} dot={{ r: 3 }}
            connectNulls={false} isAnimationActive={false} />}
      </Chart>
    </ResponsiveContainer>
  </ChartContainer>;
}
