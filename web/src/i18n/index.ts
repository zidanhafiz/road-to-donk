import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import { type Lang, STORAGE_KEY, pickLanguage } from "./language";
import { resources } from "./resources";

function readStored(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null; // storage blocked (private mode, some OBS setups)
  }
}

export function initI18n(): Lang {
  const lang = pickLanguage(window.location.search, readStored());
  void i18n.use(initReactI18next).init({
    resources,
    lng: lang,
    fallbackLng: "en",
    interpolation: { escapeValue: false }, // React escapes when rendering
  });
  document.documentElement.lang = lang;
  return lang;
}

/** Switch language from the picker and remember it in this browser. */
export function setLanguage(lang: Lang): void {
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // not saved; the switch still applies to this page
  }
  void i18n.changeLanguage(lang);
  document.documentElement.lang = lang;
}

export default i18n;
