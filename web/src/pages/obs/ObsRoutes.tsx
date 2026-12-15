import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router";
import { ObsMessage, ObsStage } from "../../obs/ObsStage";
import { ObsMatchCard } from "./ObsMatchCard";
import { ObsProgress } from "./ObsProgress";
import { ObsReplay } from "./ObsReplay";
import { ObsVsDonk } from "./ObsVsDonk";

function Unknown() {
  const { t } = useTranslation();
  return (
    <ObsStage>
      <ObsMessage role="alert">{t("obs.notFound")}</ObsMessage>
    </ObsStage>
  );
}

/**
 * OBS browser-source views (Phase 6.6): fixed 1920x1080, no navigation. Mounted at /obs/* outside the
 * app layout. Every view takes ?lang=en|id and ?transparent=1.
 */
export function ObsRoutes() {
  return (
    <Routes>
      <Route path="replay/:demoId/:round" element={<ObsReplay />} />
      <Route path="match-card/:demoId" element={<ObsMatchCard />} />
      <Route path="progress" element={<ObsProgress />} />
      <Route path="vs-donk" element={<ObsVsDonk />} />
      <Route path="*" element={<Unknown />} />
    </Routes>
  );
}
