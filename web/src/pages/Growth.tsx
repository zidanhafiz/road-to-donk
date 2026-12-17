import { Target, TrendingUp } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Navigate, useLocation, useSearchParams } from "react-router";
import { ProgressTab } from "../growth/ProgressTab";
import { type GrowthTab, growthTab, growthUrl } from "../growth/tabs";
import { VsDonkTab } from "../growth/VsDonkTab";
import { PageHeader, Tabs } from "../ui";
import { ui } from "../ui/helpers";

/**
 * Growth: Progress (numbers over time) and Me vs donk (side by side) on one page, one tab at a time.
 * The tab is in the URL (?tab=) next to each tab's own parameters (?metric=&tag= and ?map=&weapon=&appear=,
 * which do not overlap), so switching tabs keeps the other tab's choices.
 */
export function Growth() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const tab = growthTab(params);
  const select = (v: GrowthTab) =>
    setParams(
      (p) => {
        const next = new URLSearchParams(p);
        next.set("tab", v);
        return next;
      },
      { replace: true },
    );
  return (
    <div className={ui.page}>
      <PageHeader title={t("growth.title")} sub={t(tab === "progress" ? "progress.sub" : "vsDonk.sub")} />
      <Tabs
        label={t("growth.tabs")}
        value={tab}
        onChange={select}
        tabs={[
          { id: "progress", text: t("progress.title"), icon: TrendingUp },
          { id: "vs-donk", text: t("vsDonk.title"), icon: Target },
        ]}
      >
        {tab === "progress" ? <ProgressTab /> : <VsDonkTab />}
      </Tabs>
    </div>
  );
}

/** Old /progress and /vs-donk links (bookmarks, notes) land on the matching tab with their parameters. */
export function GrowthRedirect({ tab }: { tab: GrowthTab }) {
  const { search } = useLocation();
  return <Navigate to={growthUrl(tab, search)} replace />;
}
