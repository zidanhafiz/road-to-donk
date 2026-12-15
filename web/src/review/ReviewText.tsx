import { EyeOff } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useFormat } from "../i18n/useFormat";
import { cx } from "../ui/helpers";
import s from "./ReviewText.module.css";
import { type ReviewItem, renderReviewItem } from "./renderReview";

/**
 * A list of review texts (one moment, a round card, a reference block). Hindsight items are pulled
 * out of the flow into their own marked box under the rest, so they never read as what the player
 * knew at that moment.
 */
export function ReviewText({ items, className }: { items: ReviewItem[]; className?: string }) {
  const { t } = useTranslation("review");
  const fmt = useFormat();
  const known = items.filter((i) => !i.hindsight);
  const hindsight = items.filter((i) => i.hindsight);
  const lines = (list: ReviewItem[]) => (
    <ul className={s.lines}>
      {list.map((item, i) => (
        <li key={`${i}-${item.key}`} data-key={item.key}>
          {renderReviewItem(t, fmt, item)}
        </li>
      ))}
    </ul>
  );
  return (
    <div className={cx(s.review, className)}>
      {known.length > 0 && lines(known)}
      {hindsight.length > 0 && (
        <aside className={s.hindsight} aria-label={t("ui.hindsight")}>
          <p className={s.hindsightHead} title={t("ui.hindsightHint")}>
            <EyeOff size={14} aria-hidden />
            <span>{t("ui.hindsight")}</span>
            <span className={s.hindsightHint}>{t("ui.hindsightHint")}</span>
          </p>
          {lines(hindsight)}
        </aside>
      )}
    </div>
  );
}
