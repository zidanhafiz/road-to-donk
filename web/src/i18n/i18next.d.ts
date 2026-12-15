import "i18next";
import type en from "../locales/en.json";
import type reviewEn from "../locales/review/en.json";

// Typed translation keys: a misspelled key in t("...") fails the TypeScript build.
declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: "translation";
    resources: { translation: typeof en; review: typeof reviewEn };
  }
}
