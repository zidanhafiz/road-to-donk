import { useTranslation } from "react-i18next";
import { Placeholder } from "./Placeholder";

/** Stub (Phase 6 scaffold): replaced by the real page. */
export function VsDonk() {
  const { t } = useTranslation();
  return <Placeholder title={t("nav.vsDonk")} stage="6.5" />;
}
