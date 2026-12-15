import { Bomb, Crosshair, EyeOff, Flame, type LucideIcon, ListChecks, Skull, Swords } from "lucide-react";
import { memo } from "react";
import { useTranslation } from "react-i18next";
import { translated } from "../i18n/deathNote";
import { Delta } from "../ui";
import { cx } from "../ui/helpers";
import { LABEL_STYLE, type Moment, deltaText, displayPct, mmss, momentJump } from "./model";
import s from "./review.module.css";

const TYPE_ICON: Record<Moment["type"], LucideIcon> = {
  kill: Crosshair,
  death: Skull,
  duel: Swords,
  plant: Bomb,
  grenade: Flame,
  no_contact: EyeOff,
};

/** Label badge: glyph in the label's color plus the label's name (color is never the only cue). */
export function LabelBadge({ m }: { m: Moment }) {
  const { t } = useTranslation();
  if (!m.evaluated) return <span className={cx(s.badge, s.badgeQuiet)}>{t("gameReview.notJudged")}</span>;
  const st = LABEL_STYLE[m.label];
  return (
    <span className={s.badge} style={{ color: st.color, borderColor: st.color }}>
      <b aria-hidden>{st.glyph}</b>
      {translated(t, `gameReview.label.${m.label}`, m.label)}
    </span>
  );
}

/**
 * What a moment is about. For now: its reason and context keys as short labels. This is the place
 * where the G7 template sentences (one per moment, en/id from the locales) will go.
 */
export function MomentText({ m }: { m: Moment }) {
  const { t } = useTranslation();
  const grenade = m.grenade ? translated(t, `gameReview.grenade.${m.grenade}`, m.grenade) : null;
  const chips = [
    // "no clear error" only repeats the neutral label's name
    ...m.reasons.filter((k) => k !== "no_clear_error").map((k) => ({ key: `r-${k}`, text: translated(t, `gameReview.reason.${k}`, k), reason: true })),
    ...m.context
      .filter((k) => k !== "no_contact")
      .map((k) => ({
        key: `c-${k}`,
        text: k === "grenade" && grenade ? grenade : translated(t, `gameReview.context.${k}`, k),
        reason: false,
      })),
  ];
  if (!chips.length) return null;
  return (
    <span className={s.chips}>
      {chips.map((c) => (
        <span key={c.key} className={cx(s.chip, c.reason && s.chipReason)}>
          {c.text}
        </span>
      ))}
    </span>
  );
}

/**
 * The round's moments in order: label, type, opponent, clock, win chance change. A click jumps
 * playback to a few seconds before the moment; the moment being watched is highlighted.
 */
export const MomentsPanel = memo(function MomentsPanel({
  moments,
  decisiveIdx,
  activeIdx,
  t0,
  tickRate,
  onSeek,
}: {
  moments: Moment[];
  decisiveIdx: number | null;
  activeIdx: number | null;
  t0: number;
  tickRate: number;
  onSeek: (tick: number) => void;
}) {
  const { t } = useTranslation();
  return (
    <aside className={s.panel} aria-label={t("gameReview.moments")}>
      <div className={s.panelInner}>
        <h2 className={s.panelHead}>
          <ListChecks size={16} aria-hidden />
          {t("gameReview.moments")}
          <span className={s.count}>{moments.length}</span>
        </h2>
        {moments.length === 0 ? (
          <p className={s.empty}>{t("gameReview.noMoments")}</p>
        ) : (
          <ol className={s.list}>
            {moments.map((m) => {
              const Icon = TYPE_ICON[m.type];
              const time = mmss(m.clock_s);
              const wp = m.evaluated && m.wp_before != null && m.wp_after != null;
              const d = wp ? displayPct(m.wp_after!) - displayPct(m.wp_before!) : 0;
              return (
                <li key={m.idx}>
                  <button
                    type="button"
                    className={cx(s.item, m.idx === activeIdx && s.active, !m.evaluated && s.quiet)}
                    style={m.evaluated ? { borderLeftColor: LABEL_STYLE[m.label].color } : undefined}
                    title={t("gameReview.jumpTitle", { time })}
                    aria-current={m.idx === activeIdx ? "true" : undefined}
                    onClick={() => onSeek(momentJump(m, t0, tickRate))}
                  >
                    <span className={s.itemTop}>
                      <Icon size={14} aria-hidden />
                      <b>{translated(t, `gameReview.type.${m.type}`, m.type)}</b>
                      {m.opponent && <span className={s.vs}>{t("gameReview.vs", { name: m.opponent })}</span>}
                      <span className={s.clock}>{time}</span>
                    </span>
                    <span className={s.itemSub}>
                      <LabelBadge m={m} />
                      {wp && (
                        <span className={s.wp}>
                          {t("gameReview.wpChange", { before: displayPct(m.wp_before!), after: displayPct(m.wp_after!) })}{" "}
                          <Delta tone={d > 0 ? "better" : d < 0 ? "worse" : undefined}>{deltaText(m.wp_before!, m.wp_after!)}</Delta>
                        </span>
                      )}
                      {m.idx === decisiveIdx && (
                        <span className={s.decisive} title={t("gameReview.decisiveTitle")}>
                          {t("gameReview.decisive")}
                        </span>
                      )}
                    </span>
                    <MomentText m={m} />
                  </button>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </aside>
  );
});
