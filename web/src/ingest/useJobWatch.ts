import { useCallback, useEffect, useRef, useState } from "react";
import { useInvalidateAll } from "../api/queries";
import { type Job, isActive, trackJobs } from "./jobs";

/**
 * Watches the job list: when a job this page saw queued/running (or submitted) finishes, every
 * cached API read is invalidated once, so Matches, Match review etc. show the new data.
 * Returns `watch`, to register jobs right after submitting them (a fast job may finish before the
 * next poll ever shows it as active).
 */
export function useJobWatch(jobs: readonly Job[] | undefined): (submitted: readonly Job[]) => void {
  const invalidateAll = useInvalidateAll();
  const watched = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!jobs) return;
    const r = trackJobs(watched.current, jobs);
    watched.current = r.watched;
    if (r.finished.length) void invalidateAll();
  }, [jobs, invalidateAll]);

  return useCallback((submitted: readonly Job[]) => {
    for (const j of submitted) if (isActive(j.status)) watched.current.add(j.id);
  }, []);
}

/** Date.now(), refreshed every second while `ticking` (for the elapsed time of a running job). */
export function useNow(ticking: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!ticking) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [ticking]);
  return now;
}
