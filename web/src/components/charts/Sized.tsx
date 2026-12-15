import { cloneElement, type ReactElement } from "react";
import { ResponsiveContainer } from "recharts";

/**
 * Gives a Recharts chart its size: a fixed width (OBS views at 1920x1080, tests) or the width of its
 * container (pages). The height is always fixed.
 */
export function Sized({ width, height, children }: { width?: number; height: number; children: ReactElement<{ width?: number; height?: number }> }) {
  if (width != null) return cloneElement(children, { width, height });
  return (
    <ResponsiveContainer width="100%" height={height}>
      {children}
    </ResponsiveContainer>
  );
}
