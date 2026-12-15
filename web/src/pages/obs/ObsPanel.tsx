import type { ReactNode } from "react";
import { type Size, panelChart } from "../../obs/layout";
import styles from "./ObsCharts.module.css";

/** A panel of a fixed outer size with a title row; the children get the chart area left inside it. */
export function ObsPanel({ size, title, children }: { size: Size; title: ReactNode; children: (chart: Size) => ReactNode }) {
  return (
    <section className={styles.panel} style={{ width: size.width, height: size.height }}>
      <h2 className={styles.panelTitle}>{title}</h2>
      {children(panelChart(size))}
    </section>
  );
}
