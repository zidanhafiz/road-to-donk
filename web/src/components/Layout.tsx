import { NavLink, Outlet } from "react-router";
import styles from "./Layout.module.css";

const NAV = [
  { to: "/", label: "Matches", end: true },
  { to: "/match", label: "Match review" },
  { to: "/progress", label: "Progress" },
  { to: "/vs-donk", label: "Me vs donk" },
  { to: "/replay", label: "Radar replay" },
  { to: "/ingest", label: "Ingest demos" },
];

export function Layout() {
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
              end={n.end}
              className={({ isActive }) => (isActive ? `${styles.link} ${styles.active}` : styles.link)}
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
    </div>
  );
}
