import { CloudUpload, Upload } from "lucide-react";
import { Card } from "../ui";
import { ui } from "../ui/helpers";
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { keys, useUploadMutation } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import styles from "../pages/Ingest.module.css";
import { ACCEPT, type Refused, checkDemoFile, splitUpload } from "./files";
import { fileSize } from "./format";
import type { Job } from "./jobs";

interface Outcome {
  saved: string[];
  skipped: Refused[];
}

function SkippedList({ items }: { items: Refused[] }) {
  const { t } = useTranslation();
  return (
    <ul className={styles.fileList}>
      {items.map((s, i) => (
        <li key={`${s.name}-${i}`}>
          <span className={styles.file}>{s.name}</span>: {t(`ingest.skip.${s.reason}`)}
        </li>
      ))}
    </ul>
  );
}

/** Upload .dem / .dem.zst files into demos/ (or demos/pro/) and HLTV .rar archives (imported into demos/pro/);
 * the API saves them and queues their ingest or import. */
export function UploadDemos({ onQueued }: { onQueued: (jobs: Job[]) => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const qc = useQueryClient();
  const upload = useUploadMutation();
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [pro, setPro] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  const submit = () => {
    const { ok, refused } = splitUpload(files);
    const done = (saved: string[], skipped: Refused[]) => {
      setOutcome({ saved, skipped: [...refused, ...skipped] });
      setFiles([]);
      if (input.current) input.current.value = "";
    };
    if (!ok.length) return done([], []); // nothing the API would take: no request
    upload.mutate(
      { files: ok, pro },
      {
        onSuccess: (r) => {
          onQueued(r.jobs);
          void qc.invalidateQueries({ queryKey: keys.jobs() }); // start polling the new jobs
          done(r.saved, r.skipped);
        },
      },
    );
  };

  return (
    <Card title={t("ingest.upload.title")} icon={CloudUpload}>
      <p className={styles.caption}>{t("ingest.upload.hint")}</p>
      {/* the whole zone is the file input (transparent on top), so a drop anywhere on it works */}
      <div className={files.length ? `${styles.dropzone} ${styles.dropzoneFull}` : styles.dropzone}>
        <CloudUpload size={28} aria-hidden />
        <span className={styles.dropText}>{files.length ? t("ingest.upload.picked", { count: files.length }) : t("ingest.upload.drop")}</span>
        <span className={styles.muted}>.dem · .dem.zst · .rar</span>
        <input
          ref={input}
          type="file"
          multiple
          accept={ACCEPT}
          aria-label={t("ingest.upload.pick")}
          onChange={(e) => {
            setFiles(Array.from(e.target.files ?? []));
            setOutcome(null);
            upload.reset();
          }}
        />
      </div>
      {files.length > 0 && (
        <ul className={styles.fileList}>
          {files.map((f, i) => {
            const reason = checkDemoFile(f.name, f.size);
            return (
              <li key={`${f.name}-${i}`}>
                <span className={styles.file}>{f.name}</span> <span className={styles.muted}>({fileSize(fmt, f.size)})</span>
                {reason && <span className={styles.warn}> · {t(`ingest.skip.${reason}`)}</span>}
              </li>
            );
          })}
        </ul>
      )}
      <label className={styles.option}>
        <input type="checkbox" checked={pro} onChange={(e) => setPro(e.target.checked)} />
        {t("ingest.upload.pro")}
      </label>
      <div className={ui.actions}>
        <button type="button" className={ui.primary} disabled={!files.length || upload.isPending} onClick={submit}>
          <Upload size={15} aria-hidden />
          {upload.isPending ? t("ingest.upload.sending") : t("ingest.upload.submit")}
        </button>
      </div>
      {upload.isError && (
        <p role="alert" className={styles.error}>
          {t("ingest.requestFailed", { message: upload.error.message })}
        </p>
      )}
      {outcome && (
        <div role="status" className={styles.outcome}>
          {outcome.saved.length > 0 ? (
            <>
              <p className={styles.ok}>{t("ingest.upload.saved", { count: outcome.saved.length })}</p>
              <ul className={styles.fileList}>
                {outcome.saved.map((n) => (
                  <li key={n} className={styles.file}>
                    {n}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className={styles.warn}>{t("ingest.upload.nothingSaved")}</p>
          )}
          {outcome.skipped.length > 0 && (
            <>
              <p>{t("ingest.upload.skipped", { count: outcome.skipped.length })}</p>
              <SkippedList items={outcome.skipped} />
            </>
          )}
        </div>
      )}
    </Card>
  );
}
