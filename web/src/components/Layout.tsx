import { useTranslation } from "react-i18next";
import { NavLink, Outlet } from "react-router";
import { LanguagePicker } from "./LanguagePicker";
import styles from "./Layout.module.css";

const NAV = [
  { to: "/", key: "matches", end: true },
  { to: "/match", key: "match" },
  { to: "/progress", key: "progress" },
  { to: "/vs-donk", key: "vsDonk" },
  { to: "/replay", key: "replay" },
  { to: "/ingest", key: "ingest" },
] as const;

export function Layout() {
  const { t } = useTranslation();
  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <div className={styles.brand}>
          Road to <span>donk</span>
        </div>
        <nav className={styles.nav}>
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={"end" in n && n.end}
              className={({ isActive }) => (isActive ? `${styles.link} ${styles.active}` : styles.link)}
            >
              {t(`nav.${n.key}`)}
            </NavLink>
          ))}
        </nav>
        <div className={styles.spacer} />
        <LanguagePicker />
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
    </div>
  );
}
