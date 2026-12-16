import type { Schemas } from "../api/client";

export type Job = Schemas["JobInfo"];
export type JobStatus = Job["status"];

export const isActive = (status: JobStatus) => status === "queued" || status === "running";

/** Jobs that process one demo: ingest (parse + analysis) or analyze (analysis only, from the saved data). */
export const isDemoJob = (job: Job) => job.kind === "ingest" || job.kind === "analyze";

/** Ids sort numerically: the API counts them up from 1 in submit order. */
const byId = (a: Job, b: Job) => Number(a.id) - Number(b.id);

/**
 * Jobs split for display: active ones in run order (the running job first, then the queue),
 * finished ones newest first.
 */
export function groupJobs(jobs: readonly Job[]): { active: Job[]; finished: Job[] } {
  const active = jobs.filter((j) => isActive(j.status));
  active.sort((a, b) => (a.status === b.status ? byId(a, b) : a.status === "running" ? -1 : 1));
  const finished = jobs.filter((j) => !isActive(j.status)).sort((a, b) => byId(b, a));
  return { active, finished };
}

/**
 * Follow jobs from queued/running to done/failed. `watched` holds the ids of jobs last seen active
 * (or just submitted from this page). Returns the next watched set and the jobs that finished since:
 * jobs that were already finished when the page opened are not reported.
 */
export function trackJobs(watched: ReadonlySet<string>, jobs: readonly Job[]): { watched: Set<string>; finished: Job[] } {
  const next = new Set(watched);
  const finished: Job[] = [];
  for (const j of jobs) {
    if (isActive(j.status)) next.add(j.id);
    else if (next.delete(j.id)) finished.push(j);
  }
  return { watched: next, finished };
}

/** Seconds between two ISO times (end defaults to now), or null when the job has not started. */
export function elapsedSeconds(startedAt: string | null | undefined, finishedAt?: string | null, now = Date.now()): number | null {
  if (!startedAt) return null;
  const start = Date.parse(startedAt);
  const end = finishedAt ? Date.parse(finishedAt) : now;
  if (Number.isNaN(start) || Number.isNaN(end)) return null;
  return Math.max(0, Math.round((end - start) / 1000));
}
