import { useTranslation } from "react-i18next";
import { Placeholder } from "./Placeholder";

/** Stub (Phase 6 scaffold): replaced by the real page. */
export function Progress() {
  const { t } = useTranslation();
  return <Placeholder title={t("nav.progress")} stage="6.5" />;
}
