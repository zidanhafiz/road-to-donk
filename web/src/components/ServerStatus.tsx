import { useTranslation } from "react-i18next";
import { useLocation } from "react-router";
import { useServerPing } from "../api/serverPing";
import { Notice } from "../ui";
import styles from "./ServerStatus.module.css";

/** The banner shown while the local server does not answer. */
export function ServerDownBanner() {
  const { t } = useTranslation();
  return (
    <div className={styles.wrap}>
      <Notice tone="warning" role="alert">
        <p>
          <strong>{t("server.down.title")}</strong> {t("server.down.body")}
        </p>
      </Notice>
    </div>
  );
}

/** Every page pings the server (keeps a launcher-started server alive, OBS views included); the app
 * pages show a banner while it does not answer. OBS views never show it: a capture stays clean. */
export function ServerStatus() {
  const state = useServerPing();
  const { pathname } = useLocation();
  if (state === "up" || pathname.startsWith("/obs")) return null;
  return <ServerDownBanner />;
}
