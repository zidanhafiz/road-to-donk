// Chart colors and axis styling (Recharts, chosen in Phase 6.2) for the dark theme. Values mirror
// styles/tokens.css; SVG attributes need concrete colors, not CSS variables. The group colors pass the
// palette checks on the dark surface (docs/plans/ui-polish-plan.md).
export const CHART = {
  group: { jkowi: "#257de0", "donk FACEIT": "#f47230", "donk pro": "#00b894" },
  ink: "#f1f0f5",
  ink2: "#a3a1b1",
  grid: "rgba(255, 255, 255, 0.08)",
  axis: "rgba(255, 255, 255, 0.16)",
  surface: "#1d1c24", // ring around line dots, so overlapping marks stay apart
  fontSize: 12,
} as const;

export const axisTick = { fill: CHART.ink2, fontSize: CHART.fontSize };

/** Dark tooltip box shared by all charts (Recharts draws a white one by default). */
export const tooltipStyle = {
  contentStyle: {
    background: "#25242e",
    border: "1px solid rgba(255, 255, 255, 0.13)",
    borderRadius: 8,
    boxShadow: "0 8px 24px rgba(0, 0, 0, 0.35)",
    fontSize: 13,
    color: CHART.ink,
  },
  labelStyle: { color: CHART.ink, fontWeight: 600, marginBottom: 4 },
  itemStyle: { color: CHART.ink, padding: 0 },
  cursor: { stroke: "rgba(255, 255, 255, 0.25)", strokeDasharray: "4 4" },
} as const;

/** Axis tick in the UI locale with only the decimals it needs (0.5 steps must not print as "0 1 1 2"). */
export function tickNumber(fmt: { number: (v: number, digits?: number) => string }, v: number): string {
  const digits = Number.isInteger(v) ? 0 : Number.isInteger(Math.round(v * 1e6) / 1e5) ? 1 : 2;
  return fmt.number(v, digits);
}
