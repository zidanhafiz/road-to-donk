import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type Schemas, api, unwrap } from "./client";

/** Query keys, one tree per area, so a whole area can be invalidated after a write (e.g. an ingest). */
export const keys = {
  all: ["api"] as const,
  players: () => [...keys.all, "players"] as const,
  matches: (player?: string) => [...keys.all, "matches", player ?? "default"] as const,
  match: (demoId: string, player?: string) => [...keys.all, "match", demoId, player ?? "default"] as const,
  stats: (demoId: string, player?: string) => [...keys.all, "stats", demoId, player ?? "default"] as const,
  coach: (demoId: string, lang: Lang, player?: string) => [...keys.all, "coach", demoId, lang, player ?? "default"] as const,
  labels: (demoId: string, player?: string) => [...keys.all, "labels", demoId, player ?? "default"] as const,
  ghosts: (demoId: string, player?: string, round?: number) =>
    [...keys.all, "ghosts", demoId, player ?? "default", round ?? "all"] as const,
  replay: (demoId: string, round: number, p: ReplayParams) => [...keys.all, "replay", demoId, round, p] as const,
  review: (demoId: string, player?: string, round?: number) =>
    [...keys.all, "review", demoId, player ?? "default", round ?? "all"] as const,
  aiSettings: () => [...keys.all, "aiSettings"] as const,
  aiSummary: (demoId: string, lang: Lang, player?: string) => [...keys.all, "ai", demoId, player ?? "default", lang, "summary"] as const,
  aiRound: (demoId: string, round: number, lang: Lang, player?: string) =>
    [...keys.all, "ai", demoId, player ?? "default", lang, "round", round] as const,
  references: (demoId: string, player?: string) => [...keys.all, "references", demoId, player ?? "default"] as const,
  progress: (player?: string) => [...keys.all, "progress", player ?? "default"] as const,
  benchmark: (f: BenchmarkFilters) => [...keys.all, "benchmark", f] as const,
  faceit: () => [...keys.all, "faceit"] as const,
  pending: () => [...keys.all, "pending"] as const,
  storage: () => [...keys.all, "storage"] as const,
  jobs: () => [...keys.all, "jobs"] as const,
  job: (id: string) => [...keys.all, "job", id] as const,
};

type Player = "donk" | "jkowi";
/** Review language of the AI coach: the UI language. */
export type Lang = "en" | "id";
export interface ReplayParams {
  player?: Player;
  start?: number;
  ghost_query?: string;
  ghost_rank?: number;
  /** reference ghost: death tick of the case and which example (1 = first), synced at the decision point */
  ref_death?: number;
  ref_ex?: number;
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

/** The Mechanics tabs of a match (Phase 9): this match, your other matches and donk, per stat. */
export const useMatchStats = (demoId: string | undefined, player?: Player) =>
  useQuery({
    queryKey: keys.stats(demoId ?? "", player),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(await api.GET("/api/matches/{demo_id}/stats", { params: { path: { demo_id: demoId! }, query: { player } } })),
  });

/** The saved AI coach review in `lang` (free). Making one is useCoachMutation (paid). */
export const useCoach = (demoId: string | undefined, lang: Lang, player?: Player) =>
  useQuery({
    queryKey: keys.coach(demoId ?? "", lang, player),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/matches/{demo_id}/coach", { params: { path: { demo_id: demoId! }, query: { player, lang } } }),
      ),
  });

/** The user's verdicts on the death tags of a match (labels/death_tags.csv). */
export const useLabels = (demoId: string | undefined, player?: Player) =>
  useQuery({
    queryKey: keys.labels(demoId ?? "", player),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(await api.GET("/api/matches/{demo_id}/labels", { params: { path: { demo_id: demoId! }, query: { player } } })),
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

/** Game Review of one round: eval bar steps and the player's moments (Phase 7 G10). */
export const useRoundReview = (demoId: string | undefined, round: number | undefined, player?: Player) =>
  useQuery({
    queryKey: keys.review(demoId ?? "", player, round ?? -1),
    enabled: !!demoId && round != null,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/review/{demo_id}/{round_num}", {
          params: { path: { demo_id: demoId!, round_num: round! }, query: { player } },
        }),
      ),
  });

/** Per-round Game Review summary of a match: label counts and the decisive moment per round. */
export const useMatchReview = (demoId: string | undefined, player?: Player) =>
  useQuery({
    queryKey: keys.review(demoId ?? "", player),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(await api.GET("/api/review/{demo_id}", { params: { path: { demo_id: demoId! }, query: { player } } })),
  });

/** The AI setting (Phase 7 G8): mode off / match_summary / round_on_demand, and the model. Free. */
export const useAiSettings = () =>
  useQuery({ queryKey: keys.aiSettings(), queryFn: async () => unwrap(await api.GET("/api/settings/ai")) });

/** The cached AI match summary in `lang` and the estimated cost of a new one (free). Making one is useAiMutation. */
export const useAiSummary = (demoId: string | undefined, lang: Lang, player?: Player) =>
  useQuery({
    queryKey: keys.aiSummary(demoId ?? "", lang, player),
    enabled: !!demoId,
    queryFn: async () =>
      unwrap(await api.GET("/api/ai/{demo_id}/summary", { params: { path: { demo_id: demoId! }, query: { player, lang } } })),
  });

/** The cached AI explanation of one round in `lang` and the estimated cost of a new one (free). */
export const useAiRound = (demoId: string | undefined, round: number | undefined, lang: Lang, player?: Player) =>
  useQuery({
    queryKey: keys.aiRound(demoId ?? "", round ?? -1, lang, player),
    enabled: !!demoId && round != null,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/ai/{demo_id}/rounds/{round_num}", {
          params: { path: { demo_id: demoId!, round_num: round! }, query: { player, lang } },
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

/** Disk use of raw demos, archives and analysis data, the delete_raw setting, and demos that need their file again. */
export const useStorage = () =>
  useQuery({ queryKey: keys.storage(), queryFn: async () => unwrap(await api.GET("/api/storage")) });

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

/**
 * G5 references of a match: every death of the player with what pros and donk did in similar
 * situations. The first request after an ingest can take a few seconds (the API builds a cache).
 */
export const useReferences = (demoId: string | undefined, player?: Player) =>
  useQuery({
    queryKey: keys.references(demoId ?? "", player),
    enabled: !!demoId,
    staleTime: 5 * 60_000, // changes only with an ingest (which invalidates everything)
    queryFn: async () =>
      unwrap(await api.GET("/api/references/{demo_id}", { params: { path: { demo_id: demoId! }, query: { player } } })),
  });

// --- writes ---------------------------------------------------------------------------------------

/**
 * Ask Claude for a review: a PAID call (~20-60 s). Call mutate only after the user confirmed the
 * cost shown from CoachState.cost_hint; `force` replaces an existing review (paid again).
 */
export function useCoachMutation(demoId: string, lang: Lang, player?: Player) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ force = false }: { force?: boolean } = {}) =>
      unwrap(
        await api.POST("/api/matches/{demo_id}/coach", {
          params: { path: { demo_id: demoId }, query: { player, lang } },
          body: { confirm: true, force },
        }),
      ),
    onSuccess: (state) => qc.setQueryData(keys.coach(demoId, lang, player), state),
  });
}

/** Save the AI setting (free). Every AI state depends on it, so they are read again. */
export function useAiSettingsMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: Schemas["AiSettingsBody"]) => unwrap(await api.PUT("/api/settings/ai", { body })),
    onSuccess: (state) => {
      qc.setQueryData(keys.aiSettings(), state);
      return qc.invalidateQueries({ queryKey: [...keys.all, "ai"] });
    },
  });
}

/**
 * Ask Claude for the match summary (no round) or the explanation of one round: a PAID call. Call mutate
 * only after the user confirmed the estimated cost; `force` replaces an existing result (paid again).
 */
export function useAiMutation(demoId: string, lang: Lang, player?: Player, round?: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ force = false }: { force?: boolean } = {}) => {
      const body = { confirm: true, force };
      if (round == null) {
        return unwrap(await api.POST("/api/ai/{demo_id}/summary", { params: { path: { demo_id: demoId }, query: { player, lang } }, body }));
      }
      return unwrap(
        await api.POST("/api/ai/{demo_id}/rounds/{round_num}", {
          params: { path: { demo_id: demoId, round_num: round }, query: { player, lang } },
          body,
        }),
      );
    },
    onSuccess: (state) =>
      qc.setQueryData(round == null ? keys.aiSummary(demoId, lang, player) : keys.aiRound(demoId, round, lang, player), state),
  });
}

type Label = Schemas["DeathTagLabel"];
export type LabelSet = Schemas["DeathTagLabelSet"];

const sameLabel = (a: { round_num: number; death_tick: number; tag: string }, b: typeof a) =>
  a.round_num === b.round_num && a.death_tick === b.death_tick && a.tag === b.tag;

/**
 * Set death tag labels (verdict null removes one). The list updates at once and rolls back if the
 * API refuses the change; the API's answer (every label of the match) then replaces it.
 */
export function useLabelMutation(demoId: string, player?: Player) {
  const qc = useQueryClient();
  const key = keys.labels(demoId, player);
  return useMutation({
    mutationFn: async (labels: LabelSet[]) =>
      unwrap(
        await api.PUT("/api/matches/{demo_id}/labels", { params: { path: { demo_id: demoId }, query: { player } }, body: { labels } }),
      ),
    onMutate: async (labels) => {
      await qc.cancelQueries({ queryKey: key });
      const before = qc.getQueryData<Label[]>(key);
      const now = new Date().toISOString();
      const kept = (before ?? []).filter((l) => !labels.some((n) => sameLabel(l, n)));
      const added = labels.flatMap((n) => (n.verdict ? [{ ...n, verdict: n.verdict, note: n.note ?? null, labeled_at: now }] : []));
      qc.setQueryData<Label[]>(key, [...kept, ...added]);
      return { before };
    },
    onError: (_e, _v, ctx) => qc.setQueryData(key, ctx?.before),
    onSuccess: (labels) => qc.setQueryData(key, labels),
  });
}

/** Queue ingest jobs; demoIds from usePending, or undefined for every pending demo. */
export function useIngestMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (demoIds?: string[]) => unwrap(await api.POST("/api/ingest", { body: { demo_ids: demoIds ?? null } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.jobs() }),
  });
}

/** Upload demo files into demos/ (or demos/pro/ with pro); existing files are never overwritten. */
export function useUploadMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ files, pro = false }: { files: File[]; pro?: boolean }) =>
      unwrap(
        await api.POST("/api/demos/upload", {
          body: { files: [] as string[], pro },
          bodySerializer: () => {
            const form = new FormData();
            for (const f of files) form.append("files", f, f.name);
            form.append("pro", String(pro));
            return form;
          },
        }),
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.pending() });
      void qc.invalidateQueries({ queryKey: keys.storage() });
    },
  });
}

/** Import tournament .rar archives (a job). */
export function useImportMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/import")),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.jobs() }),
  });
}

/** Sync match history and Elo from FACEIT (a job; needs FACEIT_API_KEY). */
export function useFaceitSyncMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/faceit/sync")),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.jobs() }),
  });
}

/** Delete the raw files of analyzed demos (all, or demoIds) and the archives whose maps all are. Permanent:
 * call mutate only after the user confirmed. The API refuses (409) while an ingest, analyze or import job runs. */
export function useReleaseMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (demoIds?: string[]) =>
      unwrap(await api.POST("/api/storage/release", { body: { confirm: true, demo_ids: demoIds ?? null } })),
    onSuccess: (r) => {
      qc.setQueryData(keys.storage(), r.storage);
      void qc.invalidateQueries({ queryKey: keys.pending() });
    },
  });
}

/** Turn deleting raw demos after analysis on or off; returns the new storage state. */
export function useStorageSettingsMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (deleteRaw: boolean) =>
      unwrap(await api.PUT("/api/settings/storage", { body: { delete_raw: deleteRaw } })),
    onSuccess: (s) => qc.setQueryData(keys.storage(), s),
  });
}

/** After a job finishes, everything read from data/ may have changed. */
export function useInvalidateAll() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: keys.all });
}
