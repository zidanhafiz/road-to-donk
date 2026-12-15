// Chart colors and axis styling (Recharts, chosen in Phase 6.2). Values mirror styles/tokens.css;
// SVG attributes need concrete colors, not CSS variables.
export const CHART = {
  group: { jkowi: "#257de0", "donk FACEIT": "#f47230", "donk pro": "#00b894" },
  ink: "#191919",
  ink2: "#666666",
  grid: "#e7e7e7",
  fontSize: 13,
} as const;

export const axisTick = { fill: CHART.ink2, fontSize: CHART.fontSize };
