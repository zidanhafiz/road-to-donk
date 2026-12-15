import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, Tooltip, XAxis, YAxis } from "recharts";
import type { Format } from "../../i18n/format";
import { Sized } from "./Sized";
import { CHART, axisTick, tickNumber, tooltipStyle } from "./theme";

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
  width?: number; // fixed width in px (OBS views); omitted = the container's width
  xLabel?: string; // x axis title, e.g. "match #"
}

/** Width for the reference label right of the plot: ~0.6 em per character at the chart font size. */
const referenceRoom = (label: string) => Math.ceil(label.length * CHART.fontSize * 0.6) + 8;

/** One metric over matches, with an optional dashed reference line. Not animated (OBS captures). */
export function MetricLine({ data, name, value, fmt, color = CHART.group.jkowi, reference, height = 320, width, xLabel }: Props) {
  return (
    <Sized width={width} height={height}>
      {/* the reference label sits right of the plot, where it cannot cover a point */}
      <ComposedChart data={data} margin={{ top: 16, right: reference ? 24 + referenceRoom(reference.label) : 24, bottom: xLabel ? 20 : 8, left: 8 }}>
        <CartesianGrid stroke={CHART.grid} vertical={false} />
        {/* padding keeps the first and last points off the plot edge */}
        <XAxis
          dataKey="x"
          padding={{ left: 32, right: 32 }}
          tick={axisTick}
          tickLine={false}
          axisLine={{ stroke: CHART.axis }}
          label={xLabel ? { value: xLabel, position: "insideBottom", offset: -12, fill: CHART.ink2, fontSize: CHART.fontSize } : undefined}
        />
        {/* tickCount 8 gives round steps (e.g. 350, 400, ... 700) instead of 360, 450, ... */}
        <YAxis domain={["auto", "auto"]} tickCount={8} tickFormatter={(v: number) => tickNumber(fmt, v)} tick={axisTick} tickLine={false} axisLine={false} width={56} />
        <Tooltip
          {...tooltipStyle}
          formatter={(v) => [value(Number(v)), name]}
          labelFormatter={(_, p) => (p?.[0]?.payload as MetricPoint | undefined)?.label ?? ""}
        />
        {reference && (
          <ReferenceLine
            y={reference.value}
            stroke={CHART.group["donk FACEIT"]}
            strokeDasharray="6 4"
            strokeWidth={2}
            ifOverflow="extendDomain" // donk's line stays visible even when all points are far from it
            label={{ value: reference.label, position: "right", fill: CHART.ink, fontSize: CHART.fontSize }}
          />
        )}
        {/* a faint area under the line; the line and its dots carry the values */}
        <Area dataKey="v" fill={color} fillOpacity={0.1} stroke="none" connectNulls isAnimationActive={false} tooltipType="none" baseValue="dataMin" />
        <Line dataKey="v" stroke={color} strokeWidth={2.5} dot={{ r: 5, fill: color, stroke: CHART.surface, strokeWidth: 2 }} activeDot={{ r: 7, stroke: CHART.surface, strokeWidth: 2 }} connectNulls isAnimationActive={false} />
      </ComposedChart>
    </Sized>
  );
}
