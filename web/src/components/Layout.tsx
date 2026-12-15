import { ClipboardList, Crosshair, type LucideIcon, Radar, Swords, Target, TrendingUp, Upload } from "lucide-react";
import { Suspense } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, Outlet } from "react-router";
import { Card, Loading } from "../ui";
import { LanguagePicker } from "./LanguagePicker";
import styles from "./Layout.module.css";

interface NavItem {
  to: string;
  key: "matches" | "match" | "replay" | "progress" | "vsDonk" | "ingest";
  icon: LucideIcon;
  end?: boolean;
}

/** Sidebar groups: review a match, see the long-term picture, bring demos in. */
const NAV: { group: "review" | "improve" | "data"; items: NavItem[] }[] = [
  {
    group: "review",
    items: [
      { to: "/", key: "matches", icon: Swords, end: true },
      { to: "/match", key: "match", icon: ClipboardList },
      { to: "/replay", key: "replay", icon: Radar },
    ],
  },
  {
    group: "improve",
    items: [
      { to: "/progress", key: "progress", icon: TrendingUp },
      { to: "/vs-donk", key: "vsDonk", icon: Target },
    ],
  },
  { group: "data", items: [{ to: "/ingest", key: "ingest", icon: Upload }] },
];

export function Layout() {
  const { t } = useTranslation();
  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <Link to="/" className={styles.brand} aria-label={t("app.name")}>
          <span className={styles.logo} aria-hidden>
            <Crosshair size={20} strokeWidth={2.5} />
          </span>
          <span className={styles.brandText}>
            <span className={styles.brandName}>
              Road to <span>donk</span>
            </span>
            <small>{t("app.tagline")}</small>
          </span>
        </Link>
        <nav className={styles.nav} aria-label={t("app.navigation")}>
          {NAV.map((g) => (
            <div key={g.group} className={styles.group}>
              <div className={styles.groupLabel}>{t(`nav.group.${g.group}`)}</div>
              {g.items.map((n) => (
                <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => (isActive ? `${styles.link} ${styles.active}` : styles.link)}>
                  <n.icon size={18} aria-hidden />
                  <span>{t(`nav.${n.key}`)}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className={styles.footer}>
          <LanguagePicker />
        </div>
      </aside>
      <main className={styles.main}>
        {/* pages are lazy chunks (App.tsx): the sidebar stays while one loads */}
        <Suspense
          fallback={
            <Card>
              <Loading rows={6} />
            </Card>
          }
        >
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}
