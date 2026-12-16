import { CircleCheck, FolderOpen, Play } from "lucide-react";
import { Card, Loading } from "../ui";
import { ui } from "../ui/helpers";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { keys, useIngestMutation, usePending } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import styles from "../pages/Ingest.module.css";
import { fileSize } from "./format";
import type { Job } from "./jobs";

type Pending = Schemas["PendingDemo"];

/** New demos in demos/ (not parsed with this PARSE_VERSION) and matches to analyse again (analysis older than
 * ANALYSIS_VERSION, redone from the saved data without a demo file), with process buttons. */
export function PendingDemos({ onQueued }: { onQueued: (jobs: Job[]) => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const qc = useQueryClient();
  const q = usePending();
  const ingest = useIngestMutation();
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());

  const rows: Pending[] = q.data ?? [];
  const files = rows.filter((r) => r.step === "parse").length;
  const selectable = rows.filter((r) => !r.queued);
  // a demo that left the list (processed) or got queued is no longer selected
  const selected = selectable.filter((r) => picked.has(r.demo_id)).map((r) => r.demo_id);
  const allPicked = selectable.length > 0 && selected.length === selectable.length;

  const run = (demoIds?: string[]) =>
    ingest.mutate(demoIds, {
      onSuccess: (jobs) => {
        onQueued(jobs);
        setPicked(new Set());
        void qc.invalidateQueries({ queryKey: keys.pending() }); // "in the queue" marks
      },
    });

  const toggle = (id: string) =>
    setPicked((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  return (
    <Card title={t("ingest.pending.title")} icon={FolderOpen}>
      {q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <p role="alert">{t("common.error", { message: q.error.message })}</p>
      ) : !rows.length ? (
        <p className={styles.ok} role="status">
          <CircleCheck size={16} aria-hidden />
          {t("ingest.pending.none")}
        </p>
      ) : (
        <>
          <p className={styles.caption}>
            {files > 0 && `${t("ingest.pending.count", { count: files })} `}
            {rows.length > files && `${t("ingest.pending.reanalyzeCount", { count: rows.length - files })} `}
            {t("ingest.pending.hint")}
            {rows.length > files && ` ${t("ingest.pending.reanalyzeHint")}`}
          </p>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th className={styles.check}>
                    <input
                      type="checkbox"
                      aria-label={t("ingest.pending.selectAll")}
                      checked={allPicked}
                      disabled={!selectable.length}
                      onChange={() => setPicked(allPicked ? new Set() : new Set(selectable.map((r) => r.demo_id)))}
                    />
                  </th>
                  <th>{t("ingest.pending.col.file")}</th>
                  <th>{t("ingest.pending.col.source")}</th>
                  <th>{t("ingest.pending.col.folder")}</th>
                  <th className={styles.n}>{t("ingest.pending.col.size")}</th>
                  <th>{t("ingest.pending.col.status")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const folder = r.path ? r.path.slice(0, r.path.length - r.name.length) || "demos/" : null;
                  return (
                    <tr key={r.demo_id}>
                      <td className={styles.check}>
                        <input
                          type="checkbox"
                          aria-label={r.name}
                          checked={!r.queued && picked.has(r.demo_id)}
                          disabled={r.queued}
                          onChange={() => toggle(r.demo_id)}
                        />
                      </td>
                      <td className={styles.file}>{r.map ? `${r.name} · ${r.map}` : r.name}</td>
                      <td>{t(`ingest.source.${r.source}`)}</td>
                      <td>{folder ? <code>{folder}</code> : "—"}</td>
                      <td className={styles.n}>{r.size_bytes != null ? fileSize(fmt, r.size_bytes) : "—"}</td>
                      <td>
                        {r.queued ? (
                          <span className={styles.pillActive}>{t("ingest.pending.queued")}</span>
                        ) : r.step === "analyze" ? (
                          <span className={styles.pill}>{t("ingest.pending.reanalyze")}</span>
                        ) : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className={ui.actions}>
            <button
              type="button"
              className={ui.primary}
              disabled={ingest.isPending || !selectable.length}
              onClick={() => run(undefined)}
            >
              <Play size={15} aria-hidden />
              {t("ingest.pending.processAll", { count: selectable.length })}
            </button>
            <button type="button" className={ui.button} disabled={ingest.isPending || !selected.length} onClick={() => run(selected)}>
              {t("ingest.pending.processSelected", { count: selected.length })}
            </button>
          </div>
          {ingest.isError && (
            <p role="alert" className={styles.error}>
              {t("ingest.requestFailed", { message: ingest.error.message })}
            </p>
          )}
        </>
      )}
    </Card>
  );
}
