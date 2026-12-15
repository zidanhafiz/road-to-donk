import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { Matches } from "./pages/Matches";
import { Ingest } from "./pages/Ingest";
import { MatchReview } from "./pages/MatchReview";
import { ObsRoutes } from "./pages/obs/ObsRoutes";
import { Placeholder } from "./pages/Placeholder";
import { Progress } from "./pages/Progress";
import { Replay } from "./pages/Replay";
import { VsDonk } from "./pages/VsDonk";

export function App() {
  const { t } = useTranslation();
  return (
    <Routes>
      <Route path="obs/*" element={<ObsRoutes />} />
      <Route element={<Layout />}>
        <Route index element={<Matches />} />
        <Route path="match/:demoId?" element={<MatchReview />} />
        <Route path="progress" element={<Progress />} />
        <Route path="vs-donk" element={<VsDonk />} />
        <Route path="replay/:demoId?/:round?" element={<Replay />} />
        <Route path="ingest" element={<Ingest />} />
        <Route path="*" element={<Placeholder title={t("page.notFound")} stage="-" />} />
      </Route>
    </Routes>
  );
}
