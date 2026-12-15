import { Languages } from "lucide-react";
import { useTranslation } from "react-i18next";
import { setLanguage } from "../i18n";
import { LANGS } from "../i18n/language";
import styles from "./LanguagePicker.module.css";

export function LanguagePicker() {
  const { t, i18n } = useTranslation();
  return (
    <div className={styles.picker}>
      <Languages size={16} aria-hidden />
      <div className={styles.options} role="group" aria-label={t("app.language")}>
        {LANGS.map((lang) => (
          <button
            key={lang}
            type="button"
            className={styles.option}
            aria-pressed={i18n.language === lang}
            title={t(`app.languages.${lang}`)}
            onClick={() => setLanguage(lang)}
          >
            {lang.toUpperCase()}
          </button>
        ))}
      </div>
    </div>
  );
}
