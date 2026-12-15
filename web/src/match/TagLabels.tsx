import { Check, MessageSquare, X } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import type { LabelSet } from "../api/queries";
import { translated } from "../i18n/deathNote";
import { cx, ui } from "../ui/helpers";
import { findLabel } from "./helpers";
import styles from "./match.module.css";

type Death = Schemas["Death"];
type Label = Schemas["DeathTagLabel"];
type Verdict = Label["verdict"];

/**
 * The death's tags as chips with ✓ (the tag fits what happened) and ✗ (it does not); clicking the
 * active verdict again removes the label. A labelled tag can carry a short note.
 * `labels` undefined = not loaded yet: the buttons wait.
 */
export function TagLabels({ death, labels, onSet }: { death: Death; labels: readonly Label[] | undefined; onSet: (l: LabelSet) => void }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState<string | null>(null);
  const ready = labels !== undefined;

  if (!death.tags.length) return <span className={ui.chip}>{t("matchReview.noTag")}</span>;

  const set = (tag: string, verdict: Verdict | null, note: string | null) =>
    onSet({ round_num: death.round, death_tick: death.death_tick, tag, verdict, note });

  const editingLabel = editing ? findLabel(labels, death, editing) : undefined;
  const saveNote = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!editing || !editingLabel) return;
    const note = String(new FormData(e.currentTarget).get("note") ?? "").trim();
    set(editing, editingLabel.verdict, note || null);
    setEditing(null);
  };

  return (
    <>
      {death.tags.map((tag) => {
        const name = translated(t, `tag.${tag}.label`, tag);
        const label = findLabel(labels, death, tag);
        const v = label?.verdict;
        const toggle = (verdict: Verdict) => set(tag, v === verdict ? null : verdict, v === verdict ? null : (label?.note ?? null));
        return (
          <span key={tag} className={cx(ui.chip, styles.tag, styles.labelChip, v === "correct" && styles.isCorrect, v === "wrong" && styles.isWrong)}>
            <span className={styles.labelName} title={translated(t, `tag.${tag}.desc`, "")}>
              {name}
            </span>
            <button
              type="button"
              className={cx(styles.verdict, styles.correct)}
              aria-pressed={v === "correct"}
              aria-label={t("labels.correct", { tag: name })}
              title={t("labels.correctTitle", { tag: name })}
              disabled={!ready}
              onClick={() => toggle("correct")}
            >
              <Check size={13} aria-hidden />
            </button>
            <button
              type="button"
              className={cx(styles.verdict, styles.wrong)}
              aria-pressed={v === "wrong"}
              aria-label={t("labels.wrong", { tag: name })}
              title={t("labels.wrongTitle", { tag: name })}
              disabled={!ready}
              onClick={() => toggle("wrong")}
            >
              <X size={13} aria-hidden />
            </button>
            {label && (
              <button
                type="button"
                className={cx(styles.verdict, label.note && styles.hasNote)}
                aria-expanded={editing === tag}
                aria-label={t("labels.noteTitle", { tag: name })}
                title={label.note ?? t("labels.noteTitle", { tag: name })}
                onClick={() => setEditing(editing === tag ? null : tag)}
              >
                <MessageSquare size={12} aria-hidden />
              </button>
            )}
          </span>
        );
      })}
      {editing && editingLabel && (
        <form key={editing} className={styles.noteForm} onSubmit={saveNote}>
          <input
            name="note"
            className={styles.noteInput}
            defaultValue={editingLabel.note ?? ""}
            maxLength={200}
            placeholder={t("labels.notePlaceholder", { tag: translated(t, `tag.${editing}.label`, editing) })}
            aria-label={t("labels.noteTitle", { tag: translated(t, `tag.${editing}.label`, editing) })}
            autoFocus
            onKeyDown={(e) => e.key === "Escape" && setEditing(null)}
          />
          <button type="submit" className={ui.button}>
            {t("labels.save")}
          </button>
          <button type="button" className={ui.ghost} onClick={() => setEditing(null)}>
            {t("labels.cancel")}
          </button>
        </form>
      )}
    </>
  );
}
