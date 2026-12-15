import { Crosshair } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { PreaimProps } from "./preaim";
import styles from "./RadarPlayer.module.css";

/** Toolbar toggle of the pre-aim layer ("donk's eyes", Phase 7 G6). */
export function PreaimToggle({ on, onToggle, available }: PreaimProps) {
  const { t } = useTranslation();
  return (
    <button
      type="button"
      className={styles.toggle}
      aria-pressed={available && on}
      disabled={!available}
      title={t(available ? "preaim.toggleTitle" : "preaim.unavailable")}
      onClick={onToggle}
    >
      <Crosshair size={15} aria-hidden />
      {t("preaim.toggle")}
    </button>
  );
}
