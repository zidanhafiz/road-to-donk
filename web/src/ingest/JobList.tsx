import { ArrowRight, CircleCheck, CircleX, Clock, ListChecks, LoaderCircle, type LucideIcon } from "lucide-react";
import { Card, Loading } from "../ui";
import { ui } from "../ui/helpers";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { useMatches } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import styles from "../pages/Ingest.module.css";
import { clockTime } from "./format";
import { type Job, elapsedSeconds, groupJobs, isDemoJob } from "./jobs";
import { useNow } from "./useJobWatch";

const PILL: Record<Job["status"], string> = {
  queued: styles.pill,
  running: styles.pillActive,
  done: styles.pillDone,
  failed: styles.pillFailed,
};

/** Status icon next to the status word (the word carries the meaning). */
const PILL_ICON: Record<Job["status"], LucideIcon> = { queued: Clock, running: LoaderCircle, done: CircleCheck, failed: CircleX };

/** After a successful ingest or re-analysis: a link to the match review, or why there is none. */
function IngestResult({ job, matchIds }: { job: Job; matchIds: ReadonlySet<string> | undefined }) {
  const { t } = useTranslation();
  if (!isDemoJob(job) || job.status !== "done" || !job.demo_id || !matchIds) return null;
  return matchIds.has(job.demo_id) ? (
    <Link className={styles.reviewLink} to={`/match/${encodeURIComponent(job.demo_id)}`}>
      {t("ingest.jobs.openReview")}
      <ArrowRight size={14} aria-hidden />
    </Link>
  ) : (
    <span className={styles.muted}>{t("ingest.jobs.notYourMatch")}</span>
  );
}

function JobRow({ job, now, matchIds }: { job: Job; now: number; matchIds: ReadonlySet<string> | undefined }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const seconds = elapsedSeconds(job.started_at, job.finished_at, now);
  const when =
    job.status === "queued"
      ? t("ingest.jobs.queuedAt", { time: clockTime(fmt, job.created_at) })
      : t("ingest.jobs.startedAt", { time: clockTime(fmt, job.started_at) });
  const failed = job.status === "failed";
  const StatusIcon = PILL_ICON[job.status];
  return (
    <li className={styles.job}>
      <div className={styles.jobHead}>
        <span className={PILL[job.status]}>
          <StatusIcon size={13} aria-hidden className={job.status === "running" ? ui.spin : undefined} />
          {t(`ingest.status.${job.status}`)}
        </span>
        <span className={styles.kind}>{t(`ingest.kind.${job.kind}`)}</span>
        {/* import and FACEIT sync labels only repeat the kind, in English: the file name (ingest) or demo id (analyze) is what matters */}
        {isDemoJob(job) && <span className={styles.file}>{job.label}</span>}
        <span className={styles.muted}>
          {when}
          {seconds != null && ` · ${t("ingest.jobs.seconds", { seconds: fmt.number(seconds) })}`}
        </span>
        <IngestResult job={job} matchIds={matchIds} />
      </div>
      {job.message && (
        <p className={failed ? styles.error : styles.output} role={failed ? "alert" : undefined}>
          <span className={styles.outputLabel}>{t(failed ? "ingest.jobs.error" : "ingest.jobs.output")}</span>{" "}
          <code>{job.message}</code>
        </p>
      )}
      {failed && isDemoJob(job) && (
        <p className={styles.muted}>{t(job.kind === "analyze" ? "ingest.jobs.failedHintAnalyze" : "ingest.jobs.failedHint")}</p>
      )}
      {job.log.length > 0 && (
        <details className={styles.log} open={job.status === "running" || failed}>
          <summary>{t("ingest.jobs.log", { count: job.log.length })}</summary>
          <pre>{job.log.join("\n")}</pre>
        </details>
      )}
    </li>
  );
}

/** Job queue of the server: live status while active (useJobs polls), results and logs after. */
export function JobList({ jobs, isPending, error }: { jobs: Job[] | undefined; isPending: boolean; error: Error | null }) {
  const { t } = useTranslation();
  const { active, finished } = groupJobs(jobs ?? []);
  const now = useNow(active.some((j) => j.status === "running"));
  const matches = useMatches();
  const matchIds = matches.data ? new Set(matches.data.matches.map((m) => m.demo_id)) : undefined;
  const done = finished.filter((j) => j.status === "done").length;

  return (
    <Card title={t("ingest.jobs.title")} icon={ListChecks}>
      {isPending ? (
        <Loading />
      ) : error ? (
        <p role="alert">{t("common.error", { message: error.message })}</p>
      ) : !active.length && !finished.length ? (
        <p className={styles.muted}>{t("ingest.jobs.none")}</p>
      ) : (
        <>
          {active.length > 0 && (
            <>
              <h3 aria-live="polite">{t("ingest.jobs.active", { count: active.length })}</h3>
              <ul className={styles.jobs}>
                {active.map((j) => (
                  <JobRow key={j.id} job={j} now={now} matchIds={matchIds} />
                ))}
              </ul>
            </>
          )}
          {finished.length > 0 && (
            <>
              <h3>{t("ingest.jobs.finished", { done, failed: finished.length - done })}</h3>
              <ul className={styles.jobs}>
                {finished.map((j) => (
                  <JobRow key={j.id} job={j} now={now} matchIds={matchIds} />
                ))}
              </ul>
            </>
          )}
        </>
      )}
      <p className={ui.caption}>{t("ingest.jobs.memoryNote")}</p>
    </Card>
  );
}
