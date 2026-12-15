import { Bomb, Crosshair, EyeOff, Flame, type LucideIcon, ListChecks, Skull, Swords } from "lucide-react";
import { memo, useState } from "react";
import { useTranslation } from "react-i18next";
import { translated } from "../i18n/deathNote";
import { Delta } from "../ui";
import { cx } from "../ui/helpers";
import { LABEL_STYLE, type Moment, PANEL_FULL_MAX, deltaText, displayPct, mmss, momentJump, panelLines } from "./model";
import s from "./review.module.css";
import { RefChipView } from "./References";
import { ReviewText } from "./ReviewText";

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

/** What a moment is about, in sentences (en/id from the `review` locales); long ones collapse to their first line. */
export function MomentText({ m, open, onToggle }: { m: Moment; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation();
  const lines = panelLines(m);
  if (!lines.length) return null;
  const long = lines.length > PANEL_FULL_MAX;
  const shown = long && !open ? lines.slice(0, 1) : lines;
  return (
    <div className={s.momentText}>
      <ReviewText items={shown} />
      {long && (
        <button type="button" className={s.more} aria-expanded={open} onClick={onToggle}>
          {open ? t("gameReview.lessLines") : t("gameReview.moreLines", { count: lines.length - 1 })}
        </button>
      )}
    </div>
  );
}

/**
 * The round's moments in order: label, type, opponent, clock, win chance change, and the moment's
 * sentences. A click on a moment's head jumps playback to a few seconds before it (momentJump); the
 * moment being watched is highlighted. Remount it (key) for another round: expanded texts are per round.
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
  const [open, setOpen] = useState<ReadonlySet<number>>(() => new Set());
  const toggle = (idx: number) =>
    setOpen((cur) => {
      const next = new Set(cur);
      if (!next.delete(idx)) next.add(idx);
      return next;
    });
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
                <li
                  key={m.idx}
                  className={cx(s.item, m.idx === activeIdx && s.active, !m.evaluated && s.quiet)}
                  style={m.evaluated ? { borderLeftColor: LABEL_STYLE[m.label].color } : undefined}
                >
                  <button
                    type="button"
                    className={s.itemJump}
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
                      <RefChipView moment={m} />
                    </span>
                  </button>
                  <MomentText m={m} open={open.has(m.idx)} onToggle={() => toggle(m.idx)} />
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </aside>
  );
});
