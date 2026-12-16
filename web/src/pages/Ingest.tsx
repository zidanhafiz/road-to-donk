import { PageHeader } from "../ui";
import { ui } from "../ui/helpers";
import { useTranslation } from "react-i18next";
import { useJobs } from "../api/queries";
import { ArchiveImport, FaceitSync } from "../ingest/Extras";
import { JobList } from "../ingest/JobList";
import { isActive } from "../ingest/jobs";
import { PendingDemos } from "../ingest/PendingDemos";
import { StorageCard } from "../ingest/Storage";
import { UploadDemos } from "../ingest/UploadDemos";
import { useJobWatch } from "../ingest/useJobWatch";
import styles from "./Ingest.module.css";

/** Ingest demos: process new demos, upload demos, import tournament archives, FACEIT sync, storage; no terminal needed. */
export function Ingest() {
  const { t } = useTranslation();
  const jobs = useJobs();
  const watch = useJobWatch(jobs.data);
  const activeKind = (kind: string) => (jobs.data ?? []).some((j) => j.kind === kind && isActive(j.status));

  return (
    <div className={ui.page}>
      <PageHeader title={t("ingest.title")} sub={t("ingest.intro")} />
      <div className={styles.layout}>
        <div className={styles.column}>
          <PendingDemos onQueued={watch} />
          <JobList jobs={jobs.data} isPending={jobs.isPending} error={jobs.error} />
        </div>
        <div className={styles.column}>
          <UploadDemos onQueued={watch} />
          <ArchiveImport onQueued={watch} busy={activeKind("import")} />
          <FaceitSync onQueued={watch} busy={activeKind("faceit_sync")} />
          <StorageCard busy={activeKind("ingest") || activeKind("analyze") || activeKind("import")} />
        </div>
      </div>
    </div>
  );
}
