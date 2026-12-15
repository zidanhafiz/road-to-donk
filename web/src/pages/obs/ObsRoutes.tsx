import { Route, Routes } from "react-router";

/**
 * OBS browser-source views (Phase 6.6): fixed 1920x1080, no navigation. Mounted at /obs/* outside the
 * app layout. Stub (Phase 6 scaffold): the views are added here.
 */
export function ObsRoutes() {
  return (
    <Routes>
      <Route path="*" element={<p style={{ padding: 24 }}>OBS views: Phase 6.6</p>} />
    </Routes>
  );
}
