import i18n from "i18next";
import { createElement } from "react";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { ServerDownBanner } from "../components/ServerStatus";
import { resources } from "../i18n/resources";
import { PING_MS, type ServerState, startPinger } from "./serverPing";

/** Timers driven by the test: tick() runs the interval callback once. */
function manualTimers() {
  let fn: (() => void) | null = null;
  return {
    timers: {
      setInterval: (f: () => void) => {
        fn = f;
        return 1;
      },
      clearInterval: () => {
        fn = null;
      },
    },
    tick: () => fn?.(),
    running: () => fn !== null,
  };
}

const flush = () => new Promise((r) => setTimeout(r, 0));

describe("server ping", () => {
  it("stays well inside the server's 5 minute idle exit, even when a background tab is slowed to 1/min", () => {
    expect(PING_MS).toBeLessThanOrEqual(60_000);
  });

  it("reports down when the server stops answering and up when it answers again", async () => {
    const answers = [true, true, false, false, true];
    const seen: ServerState[] = [];
    const t = manualTimers();
    const pinger = startPinger(async () => answers.shift() ?? true, (s) => seen.push(s), PING_MS, t.timers);
    await flush();
    for (let i = 0; i < 4; i++) {
      t.tick();
      await flush();
    }
    expect(seen).toEqual(["down", "up"]); // changes only, not every ping
    pinger.stop();
    expect(t.running()).toBe(false);
  });

  it("poke pings at once (the page became visible again)", async () => {
    let calls = 0;
    const t = manualTimers();
    const pinger = startPinger(async () => (calls++, true), () => {}, PING_MS, t.timers);
    await pinger.poke();
    expect(calls).toBe(2); // the first ping on start, then the poke
    pinger.stop();
  });

  it("ignores an answer that arrives after stop", async () => {
    const seen: ServerState[] = [];
    let resolve: (ok: boolean) => void = () => {};
    const pinger = startPinger(() => new Promise<boolean>((r) => (resolve = r)), (s) => seen.push(s), PING_MS, manualTimers().timers);
    pinger.stop();
    resolve(false);
    await flush();
    expect(seen).toEqual([]);
  });
});

describe("server down banner", () => {
  beforeAll(async () => {
    await i18n.use(initReactI18next).init({ resources, lng: "en", fallbackLng: "en", interpolation: { escapeValue: false } });
  });

  it("tells how to start the server again", () => {
    const html = renderToString(createElement(ServerDownBanner));
    expect(html).toContain('role="alert"');
    expect(html).toContain("Road to Donk icon");
  });
});
