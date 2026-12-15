import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "./client";

/** Query keys, one tree per area, so a whole area can be invalidated after a write (e.g. an ingest). */
export const keys = {
  all: ["api"] as const,
  players: () => [...keys.all, "players"] as const,
  matches: (player?: string) => [...keys.all, "matches", player ?? "default"] as const,
  match: (demoId: string, player?: string) => [...keys.all, "match", demoId, player ?? "default"] as const,
  coach: (demoId: string, player?: string) => [...keys.all, "coach", demoId, player ?? "default"] as const,
  ghosts: (demoId: string, player?: string, round?: number) =>
    [...keys.all, "ghosts", demoId, player ?? "default", round ?? "all"] as const,
  replay: (demoId: string, round: number, p: ReplayParams) => [...keys.all, "replay", demoId, round, p] as const,
  progress: (player?: string) => [...keys.all, "progress", player ?? "default"] as const,
  benchmark: (f: BenchmarkFilters) => [...keys.all, "benchmark", f] as const,
  faceit: () => [...keys.all, "faceit"] as const,
  pending: () => [...keys.all, "pending"] as const,
  jobs: () => [...keys.all, "jobs"] as const,
  job: (id: string) => [...keys.all, "job", id] as const,
};

type Player = "donk" | "jkowi";
export interface ReplayParams {
  player?: Player;
  start?: number;
  ghost_query?: string;
  ghost_rank?: number;
}
export interface BenchmarkFilters {
  map?: string;
  weapon?: "rifle" | "sniper" | "pistol" | "smg" | "heavy";
  appear?: "crosshair" | "edge";
}

export const usePlayers = () =>
  useQuery({ queryKey: keys.players(), queryFn: async () => unwrap(await api.GET("/api/players")) });

export const useMatches = (player?: Player) =>
  useQuery({
    queryKey: keys.matches(player),
    queryFn: async () => unwrap(await api.GET("/api/matches", { params: { query: { player } } })),
  });

export const useMatch = (demoId: string | undefined, player?: Player) =>
  useQuery({
    queryKey: keys.match(demoId ?? "", player),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(await api.GET("/api/matches/{demo_id}", { params: { path: { demo_id: demoId! }, query: { player } } })),
  });

export const useCoach = (demoId: string | undefined, player?: Player) =>
  useQuery({
    queryKey: keys.coach(demoId ?? "", player),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(await api.GET("/api/matches/{demo_id}/coach", { params: { path: { demo_id: demoId! }, query: { player } } })),
  });

export const useGhosts = (demoId: string | undefined, round?: number, player?: Player) =>
  useQuery({
    queryKey: keys.ghosts(demoId ?? "", player, round),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/matches/{demo_id}/ghosts", { params: { path: { demo_id: demoId! }, query: { player, round } } }),
      ),
  });

export const useReplay = (demoId: string | undefined, round: number | undefined, p: ReplayParams = {}) =>
  useQuery({
    queryKey: keys.replay(demoId ?? "", round ?? -1, p),
    enabled: !!demoId && round != null,
    staleTime: Infinity, // a processed round does not change until it is ingested again
    queryFn: async () =>
      unwrap(
        await api.GET("/api/replay/{demo_id}/{round_num}", {
          params: { path: { demo_id: demoId!, round_num: round! }, query: p },
        }),
      ),
  });

export const useProgress = (player?: Player) =>
  useQuery({
    queryKey: keys.progress(player),
    queryFn: async () => unwrap(await api.GET("/api/progress", { params: { query: { player } } })),
  });

export const useBenchmark = (f: BenchmarkFilters = {}) =>
  useQuery({
    queryKey: keys.benchmark(f),
    queryFn: async () => unwrap(await api.GET("/api/benchmark", { params: { query: f } })),
  });

export const useFaceit = () =>
  useQuery({ queryKey: keys.faceit(), queryFn: async () => unwrap(await api.GET("/api/faceit")) });

export const usePending = () =>
  useQuery({ queryKey: keys.pending(), queryFn: async () => unwrap(await api.GET("/api/demos/pending")) });

const ACTIVE = new Set(["queued", "running"]);

/** Job list; polls every second while any job is queued or running. */
export const useJobs = () =>
  useQuery({
    queryKey: keys.jobs(),
    queryFn: async () => unwrap(await api.GET("/api/jobs")),
    refetchInterval: (q) => (q.state.data?.some((j) => ACTIVE.has(j.status)) ? 1000 : false),
  });
