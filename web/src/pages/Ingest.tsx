import { useTranslation } from "react-i18next";
import { Placeholder } from "./Placeholder";

/** Stub (Phase 6 scaffold): replaced by the real page. */
export function Ingest() {
  const { t } = useTranslation();
  return <Placeholder title={t("nav.ingest")} stage="6.5" />;
}
