import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { Matches } from "./pages/Matches";
import { Placeholder } from "./pages/Placeholder";

export function App() {
  const { t } = useTranslation();
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Matches />} />
        <Route path="match/:demoId?" element={<Placeholder title={t("nav.match")} stage="6.4" />} />
        <Route path="progress" element={<Placeholder title={t("nav.progress")} stage="6.5" />} />
        <Route path="vs-donk" element={<Placeholder title={t("nav.vsDonk")} stage="6.5" />} />
        <Route path="replay/:demoId?/:round?" element={<Placeholder title={t("nav.replay")} stage="6.3" />} />
        <Route path="ingest" element={<Placeholder title={t("nav.ingest")} stage="6.5" />} />
        <Route path="*" element={<Placeholder title={t("page.notFound")} stage="-" />} />
      </Route>
    </Routes>
  );
}
