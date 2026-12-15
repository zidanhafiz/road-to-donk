import { Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { Placeholder } from "./pages/Placeholder";

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Placeholder title="Matches" stage="6.2" />} />
        <Route path="match/:demoId?" element={<Placeholder title="Match review" stage="6.4" />} />
        <Route path="progress" element={<Placeholder title="Progress" stage="6.5" />} />
        <Route path="vs-donk" element={<Placeholder title="Me vs donk" stage="6.5" />} />
        <Route path="replay/:demoId?/:round?" element={<Placeholder title="Radar replay" stage="6.3" />} />
        <Route path="ingest" element={<Placeholder title="Ingest demos" stage="6.5" />} />
        <Route path="*" element={<Placeholder title="Not found" stage="-" />} />
      </Route>
    </Routes>
  );
}
