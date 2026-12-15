import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { makeFormat } from "./format";
import { DEFAULT_LANG, isLang } from "./language";

/** Number/date formatting for the current UI language; updates when the language changes. */
export function useFormat() {
  const { i18n } = useTranslation();
  const lang = isLang(i18n.language) ? i18n.language : DEFAULT_LANG;
  return useMemo(() => makeFormat(lang), [lang]);
}
