import { type ReactNode, useLayoutEffect } from "react";
import { useSearchParams } from "react-router";
import styles from "./ObsStage.module.css";
import { isTransparent } from "./params";

/**
 * Fixed 1920x1080 stage of an OBS browser source: no navigation, no scrollbars, dark background or
 * none at all with ?transparent=1. The language comes from ?lang= (read at start-up, never saved).
 */
export function ObsStage({ children, className }: { children: ReactNode; className?: string }) {
  const [search] = useSearchParams();
  const transparent = isTransparent(search);

  // The page background and scrollbars belong to <html>/<body>, outside React's tree
  useLayoutEffect(() => {
    const html = document.documentElement;
    html.classList.add(styles.page);
    html.classList.toggle(styles.transparent, transparent);
    return () => html.classList.remove(styles.page, styles.transparent);
  }, [transparent]);

  return <main className={`${styles.stage} ${className ?? ""}`}>{children}</main>;
}

/** A short centred line on the stage (loading, error, bad URL). */
export function ObsMessage({ children, role }: { children: ReactNode; role?: "alert" | "status" }) {
  return (
    <div className={styles.message} role={role}>
      <span>{children}</span>
    </div>
  );
}
