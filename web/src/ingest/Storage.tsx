import { HardDrive, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { useReleaseMutation, useStorage, useStorageSettingsMutation } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import { Card, ErrorNotice, Loading, Notice } from "../ui";
import { ui } from "../ui/helpers";
import styles from "../pages/Ingest.module.css";
import { fileSize } from "./format";
import { faceitRoom, releaseSummary } from "./release";

type NeedsDemo = Schemas["NeedsDemo"];

/**
 * Storage (Phase 8 8.3): disk used by raw demos, the button that deletes the ones already analyzed
 * (behind a confirmation step: permanent, not the Recycle Bin), the delete-after-analysis setting, and the
 * demos whose newer parse details would need the demo file again. `busy`: an ingest, analyze or import
 * job is active, which the API makes a release wait for.
 */
export function StorageCard({ busy }: { busy: boolean }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const storage = useStorage();
  const release = useReleaseMutation();
  const setting = useStorageSettingsMutation();
  const [asking, setAsking] = useState(false);

  if (storage.isPending) return <Card title={t("ingest.storage.title")} icon={HardDrive}><Loading /></Card>;
  if (storage.isError)
    return (
      <Card title={t("ingest.storage.title")} icon={HardDrive}>
        <ErrorNotice message={storage.error.message} />
      </Card>
    );

  const s = storage.data;
  const size = (b: number) => fileSize(fmt, b);
  const sum = releaseSummary(s);
  const freed = release.data;

  return (
    <Card title={t("ingest.storage.title")} icon={HardDrive}>
      <p className={styles.caption}>{t("ingest.storage.hint")}</p>
      <dl className={styles.storageList}>
        <dt>{t("ingest.storage.releasable")}</dt>
        <dd>{t("ingest.storage.group", { count: s.releasable.count, size: size(s.releasable.bytes) })}</dd>
        <dt>{t("ingest.storage.kept")}</dt>
        <dd>{t("ingest.storage.group", { count: s.kept.count, size: size(s.kept.bytes) })}</dd>
        <dt>{t("ingest.storage.archives")}</dt>
        <dd>
          {t("ingest.storage.archiveGroup", {
            count: s.archives.length,
            size: size(s.archives.reduce((n, a) => n + a.bytes, 0)),
            releasable: sum.archives,
          })}
        </dd>
        <dt>{t("ingest.storage.parsed")}</dt>
        <dd>{size(s.parsed_bytes)}</dd>
      </dl>

      <label className={styles.option}>
        <input
          type="checkbox"
          checked={setting.isPending ? (setting.variables ?? s.delete_raw) : s.delete_raw}
          disabled={setting.isPending}
          onChange={(e) => setting.mutate(e.target.checked)}
        />
        {t("ingest.storage.deleteRaw")}
      </label>
      <p className={styles.muted}>{t(s.delete_raw ? "ingest.storage.deleteRawOn" : "ingest.storage.deleteRawOff")}</p>

      {asking ? (
        <Notice tone="warning">
          <div className={styles.confirm} role="group" aria-label={t("ingest.storage.release", { size: size(sum.bytes) })}>
            <p>{t("ingest.storage.confirm", { demos: sum.demos, archives: sum.archives, size: size(sum.bytes) })}</p>
            <p>{t("ingest.storage.confirmKeep")}</p>
            <div className={ui.actions}>
              <button
                type="button"
                className={ui.primary}
                disabled={release.isPending || busy}
                onClick={() => release.mutate(undefined, { onSettled: () => setAsking(false) })}
              >
                <Trash2 size={15} aria-hidden />
                {t("ingest.storage.confirmYes")}
              </button>
              <button type="button" className={ui.button} disabled={release.isPending} onClick={() => setAsking(false)}>
                {t("ingest.storage.cancel")}
              </button>
            </div>
          </div>
        </Notice>
      ) : (
        <div className={ui.actions}>
          <button
            type="button"
            className={ui.button}
            disabled={sum.bytes === 0 || busy || release.isPending}
            onClick={() => {
              release.reset();
              setAsking(true);
            }}
          >
            <Trash2 size={15} aria-hidden />
            {t("ingest.storage.release", { size: size(sum.bytes) })}
          </button>
        </div>
      )}
      {busy && sum.bytes > 0 && <p className={styles.muted}>{t("ingest.storage.busy")}</p>}
      {release.isError && (
        <p role="alert" className={styles.error}>
          {t("ingest.requestFailed", { message: release.error.message })}
        </p>
      )}
      {freed && (
        <p role="status" className={styles.ok}>
          {t("ingest.storage.freed", { size: size(freed.bytes), count: freed.released.length })}
        </p>
      )}

      {s.needs_demo.length > 0 && <NeedsDemoList items={s.needs_demo} />}
    </Card>
  );
}

function NeedsDemoList({ items }: { items: NeedsDemo[] }) {
  const { t } = useTranslation();
  return (
    <details className={styles.needsDemo}>
      <summary>{t("ingest.storage.needsDemo", { count: items.length })}</summary>
      <p className={styles.muted}>{t("ingest.storage.needsDemoHint")}</p>
      <ul className={styles.fileList}>
        {items.map((d) => (
          <li key={d.demo_id}>
            <span className={styles.file}>{d.name}</span> <span className={styles.muted}>· {d.map}</span>
            {!d.usable && <span className={styles.warn}> · {t("ingest.storage.unusable")}</span>}
            <br />
            <Origin d={d} />
          </li>
        ))}
      </ul>
    </details>
  );
}

function Origin({ d }: { d: NeedsDemo }) {
  const { t } = useTranslation();
  const o = d.origin;
  if (o?.kind === "faceit" && o.match_id)
    return (
      <a href={faceitRoom(o.match_id)} target="_blank" rel="noreferrer">
        {t("ingest.storage.origin.faceit")}
      </a>
    );
  if (o?.kind === "hltv_archive" && o.archive) return <span className={styles.muted}>{t("ingest.storage.origin.archive", { name: o.archive })}</span>;
  if (o?.kind === "file") return <span className={styles.muted}>{t("ingest.storage.origin.file", { name: o.name ?? d.name })}</span>;
  return <span className={styles.muted}>{t("ingest.storage.origin.unknown")}</span>;
}
