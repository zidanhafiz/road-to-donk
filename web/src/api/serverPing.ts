import { useEffect, useState } from "react";
import { api } from "./client";
import { queryClient } from "./queryClient";

/** How often an open page tells the server it is still there (POST /api/ping). The launcher's server
 * stops after 5 minutes without one (`dashboard --idle-exit 300`); a background tab, slowed by the
 * browser to about one timer a minute, stays well inside that. */
export const PING_MS = 30_000;

export type ServerState = "up" | "down";

/** Resolves true when the server answered (any status), false when it could not be reached. */
export type PingFn = () => Promise<boolean>;

export const pingServer: PingFn = async () => {
  try {
    await api.POST("/api/ping");
    return true;
  } catch {
    return false; // fetch rejects only when nothing answers
  }
};

interface Timers {
  setInterval: (fn: () => void, ms: number) => unknown;
  clearInterval: (id: unknown) => void;
}

/** Ping now and every intervalMs; report each change of state. Returns `poke` (ping now, e.g. when the
 * page becomes visible again) and `stop`. */
export function startPinger(
  ping: PingFn,
  onChange: (s: ServerState) => void,
  intervalMs = PING_MS,
  timers: Timers = { setInterval: (f, ms) => setInterval(f, ms), clearInterval: (id) => clearInterval(id as ReturnType<typeof setInterval>) },
) {
  let state: ServerState = "up";
  let stopped = false;
  const poke = async () => {
    const ok = await ping();
    const next: ServerState = ok ? "up" : "down";
    if (stopped || next === state) return;
    state = next;
    onChange(next);
  };
  void poke();
  const id = timers.setInterval(() => void poke(), intervalMs);
  return {
    poke,
    stop: () => {
      stopped = true;
      timers.clearInterval(id);
    },
  };
}

/** The open page's heartbeat, and whether the server still answers. When it answers again (the user
 * clicked the icon), every query is fetched again. */
export function useServerPing(ping: PingFn = pingServer): ServerState {
  const [state, setState] = useState<ServerState>("up");
  useEffect(() => {
    const pinger = startPinger(ping, (s) => {
      setState(s);
      if (s === "up") void queryClient.invalidateQueries();
    });
    const onVisible = () => {
      if (document.visibilityState === "visible") void pinger.poke();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      pinger.stop();
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [ping]);
  return state;
}
