import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Format } from "../../i18n/format";
import { CHART, axisTick } from "./theme";

export interface MetricPoint {
  x: number | string; // e.g. match number
  label: string; // tooltip heading, e.g. "#4 · Dec 15, 2026 · dust2"
  v: number | null;
}

interface Props {
  data: MetricPoint[];
  name: string; // metric name in the tooltip
  value: (v: number) => string; // formats a value, e.g. fmt.ms
  fmt: Format;
  color?: string;
  reference?: { value: number; label: string } | null; // e.g. donk FACEIT's level, dashed
  height?: number;
}

/** One metric over matches, with an optional dashed reference line. Not animated (OBS captures). */
export function MetricLine({ data, name, value, fmt, color = CHART.group.jkowi, reference, height = 320 }: Props) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 16, right: 24, bottom: 8, left: 8 }}>
        <CartesianGrid stroke={CHART.grid} vertical={false} />
        {/* padding keeps the first and last points off the plot edge */}
        <XAxis dataKey="x" padding={{ left: 32, right: 32 }} tick={axisTick} tickLine={false} axisLine={{ stroke: CHART.grid }} />
        {/* tickCount 8 gives round steps (e.g. 350, 400, ... 700) instead of 360, 450, ... */}
        <YAxis domain={["auto", "auto"]} tickCount={8} tickFormatter={(v: number) => fmt.number(v)} tick={axisTick} tickLine={false} axisLine={false} width={56} />
        <Tooltip
          formatter={(v) => [value(Number(v)), name]}
          labelFormatter={(_, p) => (p?.[0]?.payload as MetricPoint | undefined)?.label ?? ""}
        />
        {reference && (
          <ReferenceLine
            y={reference.value}
            stroke={CHART.group["donk FACEIT"]}
            strokeDasharray="6 4"
            strokeWidth={2}
            label={{ value: reference.label, position: "insideTopLeft", fill: CHART.ink, fontSize: CHART.fontSize }}
          />
        )}
        <Line dataKey="v" stroke={color} strokeWidth={2.5} dot={{ r: 5, fill: color, stroke: "#fff", strokeWidth: 2 }} connectNulls isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}
