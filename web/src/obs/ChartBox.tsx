import type { ReactNode } from "react";
import styles from "./ChartBox.module.css";
import { type Size as ChartSize, innerSize } from "./layout";


/**
 * A shared chart (components/charts) on the OBS stage: drawn at box/scale and scaled up, so its
 * 13 px axis text reads as ~20 px on a stream while the SVG stays sharp; recoloured for the dark
 * stage (text and grid only, never the group colours of lines and bars).
 */
export function ChartBox({ box, scale, children }: { box: ChartSize; scale: number; children: (inner: ChartSize) => ReactNode }) {
  const inner = innerSize(box, scale);
  return (
    <div className={styles.box} style={{ width: box.width, height: box.height }}>
      <div className={styles.dark} style={{ width: inner.width, height: inner.height, transform: `scale(${scale})` }}>
        {children(inner)}
      </div>
    </div>
  );
}
