import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schemas } from "../api/client";
import { keys } from "../api/queries";
import { resources } from "../i18n/resources";
import { StorageCard } from "./Storage";
import { faceitRoom, releaseSummary } from "./release";

const GB = 1024 ** 3;

const state = (extra: Partial<Schemas["StorageState"]> = {}): Schemas["StorageState"] => ({
  delete_raw: true,
  releasable: { count: 61, bytes: 21.7 * GB },
  releasable_demos: [],
  kept: { count: 1, bytes: 0.4 * GB },
  archives: [
    { name: "a.rar", bytes: 1.1 * GB, members: 3, releasable: true },
    { name: "b.rar", bytes: 0.6 * GB, members: 2, releasable: false },
  ],
  release_bytes: 22.8 * GB,
  parsed_bytes: 1.46 * GB,
  needs_demo: [],
  ...extra,
});

function render(s: Schemas["StorageState"], busy = false, lang: "en" | "id" = "en") {
  void i18n.changeLanguage(lang);
  const qc = new QueryClient();
  qc.setQueryData(keys.storage(), s);
  return renderToString(
    <QueryClientProvider client={qc}>
      <StorageCard busy={busy} />
    </QueryClientProvider>,
  );
}

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

describe("storage card", () => {
  it("counts what a release deletes: analyzed demos and complete archives only", () => {
    expect(releaseSummary(state())).toEqual({ demos: 61, archives: 1, bytes: 22.8 * GB });
  });

  it("shows the sizes and the release button, without deleting before a confirmation", () => {
    const html = render(state());
    expect(html).toContain("Delete analyzed demo files (22.8 GB)");
    expect(html).toContain("61 demos · 21.7 GB");
    expect(html).toContain("2 · 1.7 GB (1 fully analyzed)");
    expect(html).not.toContain("Yes, delete them"); // the confirmation step needs a click first
    expect(html).toContain('checked=""'); // delete_raw on
  });

  it("disables the release while jobs run, or when nothing can be freed", () => {
    expect(render(state(), true)).toContain("Available once the running jobs finish.");
    const empty = render(state({ releasable: { count: 0, bytes: 0 }, archives: [], release_bytes: 0 }));
    expect(empty).toMatch(/<button[^>]*disabled=""[^>]*>.*Delete analyzed demo files/);
  });

  it("lists demos that need their file again, with where to get it", () => {
    const html = render(
      state({
        needs_demo: [
          { demo_id: "abcdef12", name: "1-abcdef12-x-1-1.dem", source: "faceit", map: "mirage", parse_version: 7, usable: true,
            origin: { kind: "faceit", match_id: "1-abcdef12-x", archive: null, name: null }, raw_deleted_at: "2026-12-16T10:00:00+00:00" },
          { demo_id: "ev-a-vs-b-m1-nuke", name: "ev_a-vs-b-m1-nuke.dem", source: "pro", map: "nuke", parse_version: 6, usable: false,
            origin: { kind: "hltv_archive", match_id: null, archive: "ev-a-vs-b-bo3-x.rar", name: null }, raw_deleted_at: null },
        ],
      }),
      false,
      "id",
    );
    expect(html).toContain("Perlu demo lagi untuk detail baru: 2");
    expect(html).toContain(`href="${faceitRoom("1-abcdef12-x")}"`);
    expect(html).toContain("Arsip HLTV ev-a-vs-b-bo3-x.rar");
    expect(html).toContain("tidak ikut statistik sampai diunggah lagi");
  });
});
