// Compile-time guard, checked by `tsc -b` (npm run build): translation keys are typed.
// If typing ever breaks, the misspelled key compiles and the unused @ts-expect-error fails the build.
import type { TFunction } from "i18next";

export function typedKeysGuard(t: TFunction): string[] {
  return [
    t("nav.matches"),
    // @ts-expect-error a misspelled key must not compile
    t("nav.matchez"),
  ];
}
