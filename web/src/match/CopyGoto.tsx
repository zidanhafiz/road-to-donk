import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import styles from "./match.module.css";

/** A `demo_gototick <tick>` button that copies the command for the CS2 console. */
export function CopyGoto({ tick }: { tick: number }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const id = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(id);
  }, [copied]);
  const cmd = `demo_gototick ${Math.round(tick)}`;
  return (
    <button
      type="button"
      className={styles.goto}
      title={t("matchReview.copyTitle")}
      onClick={() => void navigator.clipboard?.writeText(cmd).then(() => setCopied(true))}
    >
      {cmd}
      {copied && ` ✓ ${t("matchReview.copied")}`}
    </button>
  );
}
