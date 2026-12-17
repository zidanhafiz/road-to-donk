import { Suspense, lazy } from "react";
import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { ServerStatus } from "./components/ServerStatus";
import { Placeholder } from "./pages/Placeholder";

// Every page is its own chunk, loaded on first visit: the initial bundle holds only the shell (router,
// query client, i18n, layout). The Layout's Suspense keeps the sidebar on screen while a page loads.
const Matches = lazy(() => import("./pages/Matches").then((m) => ({ default: m.Matches })));
const MatchReview = lazy(() => import("./pages/MatchReview").then((m) => ({ default: m.MatchReview })));
const Growth = lazy(() => import("./pages/Growth").then((m) => ({ default: m.Growth })));
const GrowthRedirect = lazy(() => import("./pages/Growth").then((m) => ({ default: m.GrowthRedirect })));
const Replay = lazy(() => import("./pages/Replay").then((m) => ({ default: m.Replay })));
const Ingest = lazy(() => import("./pages/Ingest").then((m) => ({ default: m.Ingest })));
// OBS views never show the app layout, and the app never needs the OBS views
const ObsRoutes = lazy(() => import("./pages/obs/ObsRoutes").then((m) => ({ default: m.ObsRoutes })));

export function App() {
  const { t } = useTranslation();
  return (
    <>
      {/* heartbeat on every page (OBS views too) and the "server stopped" banner */}
      <ServerStatus />
      <Routes>
      <Route
        path="obs/*"
        element={
          // nothing while the chunk loads: an OBS capture shows a blank (or transparent) stage, not a spinner
          <Suspense fallback={null}>
            <ObsRoutes />
          </Suspense>
        }
      />
      <Route element={<Layout />}>
        <Route index element={<Matches />} />
        <Route path="match/:demoId?" element={<MatchReview />} />
        <Route path="growth" element={<Growth />} />
        <Route path="progress" element={<GrowthRedirect tab="progress" />} />
        <Route path="vs-donk" element={<GrowthRedirect tab="vs-donk" />} />
        <Route path="replay/:demoId?/:round?" element={<Replay />} />
        <Route path="ingest" element={<Ingest />} />
        <Route path="*" element={<Placeholder title={t("page.notFound")} stage="-" />} />
      </Route>
      </Routes>
    </>
  );
}
