import { Bar, BarChart, CartesianGrid, Cell, LabelList, Tooltip, XAxis, YAxis } from "recharts";
import type { Format } from "../../i18n/format";
import type { Group, GroupBar } from "../../stats/benchmark";
import { Sized } from "./Sized";
import { CHART, axisTick, tickNumber, tooltipStyle } from "./theme";

interface Props {
  data: GroupBar[]; // stats/benchmark panelBars() or deathTagBars()[i].bars, in group order
  groupLabel: (g: Group) => string; // y axis label per bar, so colour is never the only signal
  value: (v: number) => string; // bar-end label and tooltip value
  name: string; // what the value is, in the tooltip and as the x axis title
  sample: (n: number) => string; // tooltip line for the sample size, e.g. "duels: 324"
  fmt: Format;
  max?: number; // shared x axis maximum (e.g. 100 for percentages); omitted = fit the data
  axisTitle?: boolean; // show `name` under the x axis (default true)
  height?: number;
  width?: number; // fixed width in px (OBS views); omitted = the container's width
  labelWidth?: number; // room for the group labels
}

type Row = GroupBar & { label: string; color: string };

/** One horizontal bar per group (jkowi, donk FACEIT, donk pro) with the value at the bar end. Not animated. */
export function GroupBars({ data, groupLabel, value, name, sample, fmt, max, axisTitle = true, height = 150, width, labelWidth = 150 }: Props) {
  const rows: Row[] = data.map((d) => ({ ...d, label: groupLabel(d.group), color: CHART.group[d.group] }));
  return (
    <Sized width={width} height={height}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 56, bottom: axisTitle ? 20 : 4, left: 4 }} barCategoryGap={6}>
        <CartesianGrid stroke={CHART.grid} horizontal={false} />
        <XAxis
          type="number"
          domain={[0, max ?? "auto"]}
          tickFormatter={(v: number) => tickNumber(fmt, v)}
          tick={axisTick}
          tickLine={false}
          axisLine={{ stroke: CHART.axis }}
          label={axisTitle ? { value: name, position: "insideBottom", offset: -14, fill: CHART.ink2, fontSize: CHART.fontSize } : undefined}
        />
        <YAxis type="category" dataKey="label" width={labelWidth} tick={{ ...axisTick, fill: CHART.ink }} tickLine={false} axisLine={false} />
        <Tooltip
          {...tooltipStyle}
          cursor={{ fill: "rgba(255,255,255,0.04)" }}
          labelFormatter={(l) => String(l)}
          formatter={(v, _, item) => {
            const n = (item.payload as Row).n;
            return [`${value(Number(v))}${n != null ? ` · ${sample(n)}` : ""}`, name];
          }}
        />
        <Bar dataKey="v" radius={[0, 4, 4, 0]} isAnimationActive={false}>
          {rows.map((r) => (
            <Cell key={r.group} fill={r.color} />
          ))}
          <LabelList dataKey="v" position="right" fill={CHART.ink} fontSize={CHART.fontSize} formatter={(v) => (v == null ? "" : value(Number(v)))} />
        </Bar>
      </BarChart>
    </Sized>
  );
}
