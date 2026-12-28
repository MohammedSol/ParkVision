import { Bar, BarChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartContainer } from "@/components/ui/primitives";
import { categories, rate, type Overview } from "./model";

const style = { background: "var(--rail)", border: "var(--line)", borderRadius: 10, color: "var(--text)" };

export function Charts({ data }: { data: Overview }) {
  const slices = categories.map(({ key, name, color }) => ({ name, value: data.totals[key], fill: color }));
  const bars = data.cameras.map(c => ({ name: c.camera_id, value: c.occupancy_ratio }));
  return (
    <div className="ov-charts">
      <ChartContainer title="Occupancy Distribution">
        {data.totals.active_spaces === 0 ? <p>No active spaces</p> :
          <div className="distribution">
            <div className="ov-donut">
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <PieChart accessibilityLayer title="Active parking spaces by state">
                  <Pie data={slices} dataKey="value" innerRadius="67%" outerRadius="93%"
                    stroke="var(--surface)" strokeWidth={3} isAnimationActive={false} />
                  <Tooltip contentStyle={style} itemStyle={{ color: "var(--text)" }} />
                </PieChart>
              </ResponsiveContainer>
              <div><b>{data.totals.active_spaces}</b><span>Active spaces</span></div>
            </div>
            <ul>{slices.map(slice => <li key={slice.name}>
              <i style={{ background: slice.fill }} />{slice.name}<strong>{slice.value}</strong>
            </li>)}</ul>
          </div>}
      </ChartContainer>
      <ChartContainer title="Occupancy by Camera">
        {bars.every(bar => bar.value == null) ? <p>Occupancy rates unavailable</p> :
          <div className="bar-scroll" tabIndex={0} role="region" aria-label="Occupancy rates by camera">
            <ResponsiveContainer width="100%" height={Math.max(196, bars.length * 52)} minWidth={0}>
              <BarChart data={bars} layout="vertical" accessibilityLayer margin={{ top: 5 }}>
                <XAxis type="number" domain={[0, 1]} tickFormatter={rate} ticks={[0, .5, 1]}
                  stroke="var(--muted)" axisLine={false} tickLine={false} fontSize={12} />
                <YAxis type="category" dataKey="name" width={78} stroke="var(--text)" axisLine={false}
                  tickLine={false} interval={0} fontSize={12} tickFormatter={id => id.length > 9 ? id.slice(0,8) + "…" : id} />
                <YAxis yAxisId="rates" orientation="right" type="category" dataKey="name" width={62}
                  stroke="var(--text)" axisLine={false} tickLine={false} interval={0} fontSize={12}
                  tickFormatter={(_, index) => rate(bars[index].value)} />
                <Tooltip filterNull={false} cursor={false} contentStyle={style} itemStyle={{ color: "var(--cyan)" }}
                  formatter={value => rate(value == null ? null : Number(value))} />
                <Bar name="Occupancy" dataKey="value" barSize={16} radius={5} fill="var(--occupied)"
                  isAnimationActive={false} background={{ fill: "var(--border)", radius: 5 }} />
              </BarChart>
            </ResponsiveContainer>
          </div>}
      </ChartContainer>
    </div>
  );
}
