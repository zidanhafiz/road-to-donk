import { useTranslation } from "react-i18next";

/** Stand-in for a page that is built in a later stage of Phase 6. */
export function Placeholder({ title, stage }: { title: string; stage: string }) {
  const { t } = useTranslation();
  return (
    <section>
      <h1>{title}</h1>
      <p style={{ color: "var(--ink-2)" }}>{t("page.builtIn", { stage })}</p>
    </section>
  );
}
