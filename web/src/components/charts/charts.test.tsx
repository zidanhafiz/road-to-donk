import { renderToString } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { makeFormat } from "../../i18n/format";
import { DeathCauseBars } from "./DeathCauseBars";
import { MetricLine } from "./MetricLine";

// Recharts 3 draws its SVG only in a browser, so these tests check the sizing and the HTML around the
// charts; the drawing itself is checked in the browser at 1920x1080.
const fmt = makeFormat("id");

describe("charts sized by props (OBS views)", () => {
  it("a fixed width gives the chart exactly that size instead of the container's", () => {
    const html = renderToString(
      <MetricLine data={[{ x: 1, label: "#1", v: 500 }]} name="TTD" value={(v) => fmt.ms(v)} fmt={fmt} width={800} height={300} />,
    );
    expect(html).toContain("width:800px;height:300px");
    expect(html).not.toContain("recharts-responsive-container");
  });

  it("without a width the chart follows its container", () => {
    const html = renderToString(<MetricLine data={[]} name="TTD" value={(v) => fmt.ms(v)} fmt={fmt} />);
    expect(html).toContain("recharts-responsive-container");
  });

  it("DeathCauseBars titles each tag as text and splits a fixed width over its columns", () => {
    const html = renderToString(
      <DeathCauseBars
        data={[
          { tag: "flashed", bars: [{ group: "jkowi", v: 2, n: 155 }] },
          { tag: "crossfire", bars: [{ group: "jkowi", v: 17, n: 155 }] },
          { tag: "<b>x</b>", bars: [] },
        ]}
        tagLabel={(k) => `tag:${k}`}
        groupLabel={(g) => g}
        name="%"
        sample={(n) => `${n}`}
        fmt={fmt}
        columns={3}
        width={1248}
      />,
    );
    expect(html).toContain("tag:flashed");
    expect(html).toContain("tag:crossfire");
    expect(html).toContain("tag:&lt;b&gt;x&lt;/b&gt;"); // labels are text, never markup
    expect(html.match(/width:400px/g)).toHaveLength(3); // (1248 - 2 * 24) / 3
  });
});

describe("axis ticks", () => {
  it("keep the decimals a step needs, in the UI locale", async () => {
    const { tickNumber } = await import("./theme");
    expect([0, 0.5, 1, 1.5, 2].map((v) => tickNumber(fmt, v))).toEqual(["0", "0,5", "1", "1,5", "2"]);
    expect(tickNumber(fmt, 0.25)).toBe("0,25");
    expect(tickNumber(fmt, 1250)).toBe("1.250");
  });
});
