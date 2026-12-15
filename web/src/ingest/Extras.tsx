import { Archive, RefreshCw } from "lucide-react";
import { Card, Loading, Notice } from "../ui";
import { ui } from "../ui/helpers";
import { useTranslation } from "react-i18next";
import { useFaceit, useFaceitSyncMutation, useImportMutation } from "../api/queries";
import styles from "../pages/Ingest.module.css";
import type { Job } from "./jobs";

/** Extract tournament .rar archives from demos/ into demos/pro/ and process the new demos (a job). */
export function ArchiveImport({ onQueued, busy }: { onQueued: (jobs: Job[]) => void; busy: boolean }) {
  const { t } = useTranslation();
  const run = useImportMutation();
  return (
    <Card title={t("ingest.archive.title")} icon={Archive}>
      <p className={styles.caption}>{t("ingest.archive.hint")}</p>
      <div className={ui.actions}>
        <button type="button" className={ui.button} disabled={run.isPending || busy} onClick={() => run.mutate(undefined, { onSuccess: (j) => onQueued([j]) })}>
          <Archive size={15} aria-hidden />
          {t("ingest.archive.run")}
        </button>
      </div>
      {run.isError && (
        <p role="alert" className={styles.error}>
          {t("ingest.requestFailed", { message: run.error.message })}
        </p>
      )}
    </Card>
  );
}

/** FACEIT sync (a job) when a FACEIT_API_KEY is set; otherwise how to set one. */
export function FaceitSync({ onQueued, busy }: { onQueued: (jobs: Job[]) => void; busy: boolean }) {
  const { t } = useTranslation();
  const faceit = useFaceit();
  const run = useFaceitSyncMutation();
  return (
    <Card title={t("ingest.faceit.title")} icon={RefreshCw}>
      {faceit.isPending ? (
        <Loading />
      ) : faceit.isError ? (
        <p role="alert">{t("common.error", { message: faceit.error.message })}</p>
      ) : faceit.data.configured ? (
        <>
          <p className={styles.caption}>{t("ingest.faceit.hint")}</p>
          <div className={ui.actions}>
            <button type="button" className={ui.button} disabled={run.isPending || busy} onClick={() => run.mutate(undefined, { onSuccess: (j) => onQueued([j]) })}>
              <RefreshCw size={15} aria-hidden />
              {t("ingest.faceit.run")}
            </button>
          </div>
          {run.isError && (
            <p role="alert" className={styles.error}>
              {t("ingest.requestFailed", { message: run.error.message })}
            </p>
          )}
        </>
      ) : (
        <Notice role="note">
          <p>{t("ingest.faceit.unavailable")}</p>
          <p>
            {t("ingest.faceit.setup")} <code>FACEIT_API_KEY=…</code>
          </p>
        </Notice>
      )}
    </Card>
  );
}
