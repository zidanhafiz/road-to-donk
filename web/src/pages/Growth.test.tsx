import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeAll, describe, expect, it } from "vitest";
import { resources } from "../i18n/resources";
import { growthTab, growthUrl } from "../growth/tabs";
import { Growth } from "./Growth";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", fallbackLng: "en", interpolation: { escapeValue: false } });
});

function render(url: string) {
  // no data in the cache: each tab shows its loading state, which is enough to tell them apart
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } });
  return renderToString(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path="growth" element={<Growth />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const selected = (html: string) => [...html.matchAll(/role="tab" aria-selected="true"[^>]*>(?:<svg.*?<\/svg>)?([^<]+)/g)].map((m) => m[1]);

describe("Growth page", () => {
  it("opens on Progress when ?tab= is missing or unknown", () => {
    expect(growthTab(new URLSearchParams(""))).toBe("progress");
    expect(growthTab(new URLSearchParams("tab=nope"))).toBe("progress");
    const html = render("/growth");
    expect(html).toContain('role="tablist"');
    expect(selected(html)).toEqual(["Progress"]);
    expect(html).toContain(i18n.t("progress.sub"));
  });

  it("shows the Me vs donk tab from ?tab=vs-donk", () => {
    const html = render("/growth?tab=vs-donk&map=nuke");
    expect(selected(html)).toEqual(["Me vs donk"]);
    expect(html).toContain(i18n.t("vsDonk.sub"));
  });

  it("sends old /progress and /vs-donk links to their tab with their parameters", () => {
    expect(growthUrl("progress", "?metric=ttd&tag=crossfire")).toBe("/growth?metric=ttd&tag=crossfire&tab=progress");
    expect(growthUrl("vs-donk", "")).toBe("/growth?tab=vs-donk");
    expect(growthUrl("vs-donk", "?tab=progress&map=nuke")).toBe("/growth?tab=vs-donk&map=nuke");
  });
});
