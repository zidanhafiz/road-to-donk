import { ChevronLeft, ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useFormat } from "../i18n/useFormat";
import { cx, ui } from "../ui/helpers";
import type { Page } from "./list";
import styles from "./Pager.module.css";

/** "1–25 of 60" and previous / next page buttons (the buttons only when there is more than one page). */
export function Pager({ page, total, onPage }: { page: Page; total: number; onPage: (page: number) => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <nav className={styles.pager} aria-label={t("matches.pager.label")}>
      <span className={styles.range} aria-live="polite">
        {t("matches.pager.range", { from: fmt.number(page.from), to: fmt.number(page.to), total: fmt.number(total) })}
      </span>
      {page.pages > 1 && (
        <span className={styles.buttons}>
          <button type="button" className={cx(ui.button, styles.step)} disabled={page.page <= 1} onClick={() => onPage(page.page - 1)}>
            <ChevronLeft size={16} aria-hidden />
            {t("matches.pager.prev")}
          </button>
          <span className={styles.page}>{t("matches.pager.page", { page: fmt.number(page.page), pages: fmt.number(page.pages) })}</span>
          <button type="button" className={cx(ui.button, styles.step)} disabled={page.page >= page.pages} onClick={() => onPage(page.page + 1)}>
            {t("matches.pager.next")}
            <ChevronRight size={16} aria-hidden />
          </button>
        </span>
      )}
    </nav>
  );
}
