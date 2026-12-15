import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { cx, ui } from "../ui/helpers";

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
      className={cx(ui.ghost, ui.mono)}
      title={t("matchReview.copyTitle")}
      onClick={() => void navigator.clipboard?.writeText(cmd).then(() => setCopied(true))}
    >
      {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
      {cmd}
      {copied && ` ${t("matchReview.copied")}`}
    </button>
  );
}
