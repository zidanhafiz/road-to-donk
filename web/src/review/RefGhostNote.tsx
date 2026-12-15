import { Crosshair, Ghost, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { useFormat } from "../i18n/useFormat";
import type { Replay } from "../replay/engine";
import { FOLLOW_COLOR } from "../replay/draw";
import { ghostInfo } from "../replay/ghostText";
import s from "./references.module.css";

/** Above the radar while a reference example plays as the ghost: who, from where, and a way to remove it. */
export function RefGhostNote({ ghost, onRemove }: { ghost: Schemas["ReplayGhost"]; onRemove: () => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <p className={s.pageNote}>
      <Ghost size={15} aria-hidden className={s.ghostIcon} />
      <span>{ghostInfo(t, fmt, ghost)}</span>
      <button type="button" className={s.noteBtn} onClick={onRemove}>
        <X size={13} aria-hidden /> {t("references.removeGhost")}
      </button>
    </p>
  );
}

/** ?follow=<steamid>: which player is highlighted on the radar, or that they are not in this round. */
export function FollowNote({ replay, sid, onStop }: { replay: Replay; sid: string; onStop: () => void }) {
  const { t } = useTranslation();
  const p = replay.players.find((x) => x.sid === sid);
  return (
    <p className={s.pageNote}>
      <Crosshair size={15} aria-hidden style={{ color: FOLLOW_COLOR }} />
      <span>{p ? t("references.following", { name: p.name, team: p.team }) : t("references.followMissing", { sid })}</span>
      <button type="button" className={s.noteBtn} onClick={onStop}>
        <X size={13} aria-hidden /> {t("references.stopFollow")}
      </button>
    </p>
  );
}
