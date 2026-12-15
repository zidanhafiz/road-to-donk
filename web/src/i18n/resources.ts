import en from "../locales/en.json";
import id from "../locales/id.json";
import reviewEn from "../locales/review/en.json";
import reviewId from "../locales/review/id.json";

// `review`: Game Review texts (Phase 7 G7), keyed by the API's template keys; see src/review/.
export const resources = {
  en: { translation: en, review: reviewEn },
  id: { translation: id, review: reviewId },
} as const;
