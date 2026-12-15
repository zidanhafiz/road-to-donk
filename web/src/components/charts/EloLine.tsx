import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts";
import type { Format } from "../../i18n/format";
import type { EloPoint } from "../../stats/progress";
import { Sized } from "./Sized";
import { CHART, axisTick, tickNumber, tooltipStyle } from "./theme";

interface Props {
  data: EloPoint[]; // stats/progress eloPoints(): oldest first
  fmt: Format;
  label: (p: EloPoint) => string; // tooltip heading, e.g. date and time of the snapshot
  detail: (p: EloPoint) => string; // tooltip line, e.g. "Elo 1,234 · level 6"
  color?: string;
  height?: number;
  width?: number; // fixed width in px (OBS views); omitted = the container's width
}

/** FACEIT Elo snapshots on a time axis (snapshots are taken at each sync, not per match). Not animated. */
export function EloLine({ data, fmt, label, detail, color = CHART.group.jkowi, height = 260, width }: Props) {
  return (
    <Sized width={width} height={height}>
      <LineChart data={data} margin={{ top: 16, right: 24, bottom: 8, left: 8 }}>
        <CartesianGrid stroke={CHART.grid} vertical={false} />
        <XAxis
          dataKey="t"
          type="number"
          scale="time"
          domain={["dataMin", "dataMax"]}
          padding={{ left: 32, right: 32 }}
          tickFormatter={(t: number) => fmt.date(new Date(t).toISOString())}
          tick={axisTick}
          tickLine={false}
          axisLine={{ stroke: CHART.axis }}
          minTickGap={48}
        />
        <YAxis domain={["auto", "auto"]} tickCount={6} tickFormatter={(v: number) => tickNumber(fmt, v)} tick={axisTick} tickLine={false} axisLine={false} width={56} />
        <Tooltip
          {...tooltipStyle}
          formatter={(_, __, item) => [detail(item.payload as EloPoint), ""]}
          separator=""
          labelFormatter={(_, p) => {
            const pt = p?.[0]?.payload as EloPoint | undefined;
            return pt ? label(pt) : "";
          }}
        />
        <Line dataKey="elo" stroke={color} strokeWidth={2.5} dot={{ r: 5, fill: color, stroke: CHART.surface, strokeWidth: 2 }} isAnimationActive={false} />
      </LineChart>
    </Sized>
  );
}
