// The chart components, loaded on first use: Recharts is ~140 KB gzip, which would otherwise double the
// initial bundle (budget < 200 KB gzip, migration plan section 6) for pages without charts.
// Same props as the components themselves; while the chunk loads, an empty box of the chart's height
// keeps the layout still.
import { Suspense, lazy, type ComponentProps } from "react";

const MetricLineChunk = lazy(() => import("./MetricLine").then((m) => ({ default: m.MetricLine })));
const EloLineChunk = lazy(() => import("./EloLine").then((m) => ({ default: m.EloLine })));
const GroupBarsChunk = lazy(() => import("./GroupBars").then((m) => ({ default: m.GroupBars })));
const DeathCauseBarsChunk = lazy(() => import("./DeathCauseBars").then((m) => ({ default: m.DeathCauseBars })));

const Box = ({ height, width }: { height: number; width?: number }) => <div style={{ height, width }} />;

export function MetricLine(props: ComponentProps<typeof MetricLineChunk>) {
  return (
    <Suspense fallback={<Box height={props.height ?? 320} width={props.width} />}>
      <MetricLineChunk {...props} />
    </Suspense>
  );
}

export function EloLine(props: ComponentProps<typeof EloLineChunk>) {
  return (
    <Suspense fallback={<Box height={props.height ?? 260} width={props.width} />}>
      <EloLineChunk {...props} />
    </Suspense>
  );
}

export function GroupBars(props: ComponentProps<typeof GroupBarsChunk>) {
  return (
    <Suspense fallback={<Box height={props.height ?? 150} width={props.width} />}>
      <GroupBarsChunk {...props} />
    </Suspense>
  );
}

export function DeathCauseBars(props: ComponentProps<typeof DeathCauseBarsChunk>) {
  return (
    <Suspense fallback={<Box height={(props.chartHeight ?? 130) * Math.ceil(props.data.length / (props.columns ?? 2))} width={props.width} />}>
      <DeathCauseBarsChunk {...props} />
    </Suspense>
  );
}
