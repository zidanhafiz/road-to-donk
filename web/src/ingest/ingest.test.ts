import { describe, expect, it } from "vitest";
import { makeFormat } from "../i18n/format";
import { MAX_UPLOAD_BYTES, checkDemoFile, sourceOfPath, splitUpload } from "./files";
import { fileSize } from "./format";
import { elapsedSeconds, groupJobs, type Job, trackJobs } from "./jobs";

const job = (id: string, status: Job["status"], extra: Partial<Job> = {}): Job => ({
  id,
  kind: "ingest",
  label: `${id}.dem`,
  demo_id: id,
  status,
  created_at: "2026-12-15T10:00:00+00:00",
  started_at: null,
  finished_at: null,
  message: null,
  log: [],
  ...extra,
});

describe("checkDemoFile", () => {
  it("accepts what the API accepts", () => {
    expect(checkDemoFile("1-abcdef12-0000-0000-0000-000000000000-1-1.dem.zst", 10)).toBeNull();
    expect(checkDemoFile("team-a-vs-b-m1-mirage.dem", 10)).toBeNull();
    expect(checkDemoFile("vitality vs spirit (m2) + extra.dem", 10)).toBeNull();
    expect(checkDemoFile("pgl-masters-2026-spirit-vs-furia-bo3-abc123.rar", 10)).toBeNull(); // HLTV archive
  });

  it("refuses other names like the API does", () => {
    for (const name of ["notes.txt", "x.zst", "x.dem.part", ".hidden.dem", "a/b.dem", "a\\b.dem", "x.rar.part", "x.zip", ""]) {
      expect(checkDemoFile(name, 10), name).toBe("bad_name");
    }
  });

  it("refuses files over the upload limit", () => {
    expect(checkDemoFile("big.dem", MAX_UPLOAD_BYTES)).toBeNull();
    expect(checkDemoFile("big.dem", MAX_UPLOAD_BYTES + 1)).toBe("too_large");
  });

  it("splits a selection into files to send and refusals", () => {
    const { ok, refused } = splitUpload([
      { name: "a.dem", size: 1 },
      { name: "readme.md", size: 1 },
    ]);
    expect(ok.map((f) => f.name)).toEqual(["a.dem"]);
    expect(refused).toEqual([{ name: "readme.md", reason: "bad_name" }]);
  });
});

describe("sourceOfPath", () => {
  it("reads the folder", () => {
    expect(sourceOfPath("demos/pro/x.dem")).toBe("pro");
    expect(sourceOfPath("demos\\pro\\x.dem")).toBe("pro");
    expect(sourceOfPath("demos/1-abc.dem.zst")).toBe("faceit");
    expect(sourceOfPath("demos/promo.dem")).toBe("faceit");
  });
});

describe("groupJobs", () => {
  it("puts the running job first, then the queue in order, then finished newest first", () => {
    const { active, finished } = groupJobs([
      job("5", "queued"),
      job("4", "queued"),
      job("3", "running"),
      job("1", "done"),
      job("2", "failed"),
      job("10", "done"),
    ]);
    expect(active.map((j) => j.id)).toEqual(["3", "4", "5"]);
    expect(finished.map((j) => j.id)).toEqual(["10", "2", "1"]);
  });
});

describe("trackJobs", () => {
  it("reports a job once, when it goes from active to finished", () => {
    let s = trackJobs(new Set(), [job("1", "done"), job("2", "running")]);
    expect(s.finished).toEqual([]); // 1 was finished before the page saw it
    s = trackJobs(s.watched, [job("1", "done"), job("2", "running")]);
    expect(s.finished).toEqual([]);
    s = trackJobs(s.watched, [job("1", "done"), job("2", "failed")]);
    expect(s.finished.map((j) => j.id)).toEqual(["2"]);
    s = trackJobs(s.watched, [job("1", "done"), job("2", "failed")]);
    expect(s.finished).toEqual([]);
  });

  it("reports a submitted job that finished before the next poll", () => {
    const s = trackJobs(new Set(["7"]), [job("7", "done")]);
    expect(s.finished.map((j) => j.id)).toEqual(["7"]);
    expect([...s.watched]).toEqual([]);
  });
});

describe("elapsedSeconds", () => {
  it("measures started-to-finished, or to now while running", () => {
    expect(elapsedSeconds(null)).toBeNull();
    expect(elapsedSeconds("2026-12-15T10:00:00+00:00", "2026-12-15T10:00:27+00:00")).toBe(27);
    expect(elapsedSeconds("2026-12-15T10:00:00+00:00", null, Date.parse("2026-12-15T10:00:05Z"))).toBe(5);
  });
});

describe("fileSize", () => {
  it("uses MB below 1 GB and the language's separators", () => {
    const en = makeFormat("en");
    const id = makeFormat("id");
    expect(fileSize(en, 292 * 1024 ** 2)).toBe("292 MB");
    expect(fileSize(en, 8.5 * 1024 ** 2)).toBe("8.5 MB");
    expect(fileSize(id, 8.5 * 1024 ** 2)).toBe("8,5 MB");
    expect(fileSize(en, 1.25 * 1024 ** 3)).toBe("1.2 GB"); // half-even, like the rest of the app
    expect(fileSize(en, 11)).toBe("1 KB");
    expect(fileSize(id, 12_000)).toBe("12 KB");
  });
});
