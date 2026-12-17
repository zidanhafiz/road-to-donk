import { Check, Pencil, RotateCcw, X } from "lucide-react";
import { type FormEvent, type KeyboardEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { useSetMatchDate } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import { cx, ui } from "../ui/helpers";
import { EARLIEST_INPUT, fromInput, inputValue, toInput } from "./date";
import styles from "./DateCell.module.css";

type Row = Schemas["MatchRow"];

/** The match date in local time ("~" = estimated), with a button to enter the real start time.
 *  Demos are ingested in bulk with the estimate (download time) and dated here later. */
export function DateCell({ row }: { row: Row }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const save = useSetMatchDate();
  const [draft, setDraft] = useState<string | null>(null); // null = not editing
  const [latest, setLatest] = useState(""); // now, when the editor opened: a match cannot start later

  const source = t(`matches.date.source.${row.date_source}`);
  const close = () => {
    setDraft(null);
    save.reset();
  };
  const submit = (playedAt: string | null) => save.mutate({ demoId: row.demo_id, playedAt }, { onSuccess: close });
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const iso = draft ? fromInput(draft) : null;
    if (iso) submit(iso);
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Escape") close();
  };

  return (
    // clicks here must not open the match (the row's click)
    <td className={styles.cell} onClick={(e) => e.stopPropagation()}>
      {draft == null ? (
        <span className={styles.view}>
          <span title={`${fmt.dateTime(row.played_at)} · ${source}`}>
            {row.date_known ? "" : "~"}
            {fmt.date(row.played_at)}
          </span>
          <button
            type="button"
            className={cx(ui.ghost, styles.icon, row.date_source === "estimate" && styles.todo)}
            title={t("matches.date.edit")}
            aria-label={t("matches.date.editFor", { no: row.match_no })}
            onClick={() => {
              setLatest(inputValue(new Date()));
              setDraft(toInput(row.played_at));
            }}
          >
            <Pencil size={14} aria-hidden />
          </button>
        </span>
      ) : (
        <form className={styles.form} onSubmit={onSubmit} onKeyDown={onKeyDown}>
          <input
            type="datetime-local"
            className={styles.input}
            value={draft}
            min={EARLIEST_INPUT}
            max={latest}
            required
            autoFocus
            aria-label={t("matches.date.input", { no: row.match_no })}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button type="submit" className={cx(ui.primary, styles.icon)} disabled={save.isPending || !fromInput(draft)} title={t("matches.date.save")} aria-label={t("matches.date.save")}>
            <Check size={14} aria-hidden />
          </button>
          {row.date_source === "manual" && (
            <button type="button" className={cx(ui.button, styles.icon)} disabled={save.isPending} title={t("matches.date.reset")} aria-label={t("matches.date.reset")} onClick={() => submit(null)}>
              <RotateCcw size={14} aria-hidden />
            </button>
          )}
          <button type="button" className={cx(ui.ghost, styles.icon)} title={t("matches.date.cancel")} aria-label={t("matches.date.cancel")} onClick={close}>
            <X size={14} aria-hidden />
          </button>
          {save.isError && (
            <span className={styles.error} role="alert">
              {save.error.message}
            </span>
          )}
        </form>
      )}
    </td>
  );
}
