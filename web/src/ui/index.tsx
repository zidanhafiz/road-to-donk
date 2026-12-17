import { ChevronDown, ChevronsDown, ChevronsUp, CircleAlert, CircleCheck, Inbox, Info, type LucideIcon, TriangleAlert } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useId, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { type Tone, cx, mapArt } from "./helpers";
import s from "./ui.module.css";

/** Page title, an optional line under it, and controls on the right (e.g. a match picker). */
export function PageHeader({ title, sub, children }: { title: ReactNode; sub?: ReactNode; children?: ReactNode }) {
  return (
    <header className={s.pageHeader}>
      <div>
        <h1 className={s.pageTitle}>{title}</h1>
        {sub && <p className={s.pageSub}>{sub}</p>}
      </div>
      {children && <div className={s.pageActions}>{children}</div>}
    </header>
  );
}

/** A surface with an optional icon + title row. `flush` lets a table run to the card edges. */
export function Card({
  title,
  icon: Icon,
  hint,
  actions,
  flush,
  id,
  className,
  children,
}: {
  title?: ReactNode;
  icon?: LucideIcon;
  hint?: ReactNode;
  actions?: ReactNode;
  flush?: boolean;
  id?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section id={id} className={cx(s.card, flush && s.flush, className)}>
      {(title || actions) && (
        <div className={s.cardHead}>
          {title && (
            <h2 className={s.cardTitle}>
              {Icon && <Icon size={18} aria-hidden />}
              {title}
            </h2>
          )}
          {hint && <span className={s.cardHint}>{hint}</span>}
          {actions && <div className={s.cardActions}>{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

/** Arrow + text for a comparison; the arrow and the words carry the meaning, the color repeats it. */
export function Delta({ tone, children }: { tone?: Tone; children: ReactNode }) {
  const Icon = tone === "better" ? ChevronsUp : tone === "worse" ? ChevronsDown : null;
  return (
    <span className={cx(s.delta, tone === "better" ? s.good : tone === "worse" ? s.bad : s.neutral)}>
      {Icon && <Icon size={15} aria-hidden />}
      {children}
    </span>
  );
}

/** A headline number: label, value, and an optional comparison line under it. */
export function StatTile({ label, icon: Icon, value, sub, tone }: { label: ReactNode; icon?: LucideIcon; value: ReactNode; sub?: ReactNode; tone?: Tone }) {
  return (
    <div className={cx(s.tile, tone && s[tone])}>
      <div className={s.tileLabel}>
        {Icon && <Icon size={14} aria-hidden />}
        {label}
      </div>
      <div className={s.tileValue}>{value}</div>
      {sub && <div className={s.tileSub}>{tone ? <Delta tone={tone}>{sub}</Delta> : sub}</div>}
    </div>
  );
}

export function Tiles({ children }: { children: ReactNode }) {
  return <div className={s.tiles}>{children}</div>;
}

const NOTICE_ICON = { info: Info, warning: TriangleAlert, error: CircleAlert, success: CircleCheck } as const;

/** A callout with an icon; role is passed by the caller (status, alert, note) where it matters. */
export function Notice({ tone = "info", role, className, children }: { tone?: keyof typeof NOTICE_ICON; role?: string; className?: string; children: ReactNode }) {
  const Icon = NOTICE_ICON[tone];
  return (
    <div className={cx(s.notice, s[tone], className)} role={role}>
      <Icon size={17} aria-hidden />
      <div>{children}</div>
    </div>
  );
}

/** Placeholder bars while a query loads; the text stays for screen readers and tests. */
export function Loading({ rows = 3 }: { rows?: number }) {
  const { t } = useTranslation();
  return (
    <div className={s.skeleton} role="status" aria-label={t("common.loading")}>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className={s.skeletonBar} style={{ width: `${92 - i * 17}%` }} />
      ))}
      <span style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>{t("common.loading")}</span>
    </div>
  );
}

export function ErrorNotice({ message }: { message: string }) {
  const { t } = useTranslation();
  return (
    <Notice tone="error" role="alert">
      <p>{t("common.error", { message })}</p>
    </Notice>
  );
}

/** No data yet: an icon, a line, and the way to fix it (the Ingest page by default). */
export function EmptyState({ text, action }: { text?: ReactNode; action?: ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className={s.empty}>
      <Inbox size={36} aria-hidden />
      <p>{text ?? t("common.noData")}</p>
      {action ?? (
        <Link className={s.primary} to="/ingest">
          {t("common.openIngest")}
        </Link>
      )}
    </div>
  );
}

/** Labelled <select> with the theme's chevron. */
export function SelectField({
  label,
  value,
  onChange,
  children,
  width,
  ariaLabel,
}: {
  label?: ReactNode;
  value: string | number;
  onChange: (v: string) => void;
  children: ReactNode;
  width?: number | string;
  ariaLabel?: string;
}) {
  const select = (
    <span className={s.selectWrap} style={{ width }}>
      <select value={value} aria-label={ariaLabel} onChange={(e) => onChange(e.target.value)}>
        {children}
      </select>
      <ChevronDown size={16} aria-hidden />
    </span>
  );
  if (!label) return select;
  return (
    <label className={s.field} style={{ width }}>
      {label}
      {select}
    </label>
  );
}

/** Segmented single choice (radio group). */
export function Segmented<T extends string>({ label, options, value, onChange }: { label: string; options: { id: T; text: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className={s.segmented} role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.id} type="button" role="radio" aria-checked={o.id === value} className={s.segOption} onClick={() => onChange(o.id)}>
          {o.text}
        </button>
      ))}
    </div>
  );
}

/**
 * Tab bar with one panel: only the chosen tab's content is rendered. Arrow keys, Home and End move between
 * tabs and select at once (roving tabindex, WAI-ARIA tabs pattern). The caller keeps the value (e.g. in
 * the URL).
 */
export function Tabs<T extends string>({
  label,
  tabs,
  value,
  onChange,
  children,
}: {
  label: string;
  tabs: { id: T; text: ReactNode; icon?: LucideIcon }[];
  value: T;
  onChange: (v: T) => void;
  children: ReactNode;
}) {
  const base = useId();
  const list = useRef<HTMLDivElement>(null);
  const tabId = (id: T) => `${base}-tab-${id}`;
  const onKey = (e: KeyboardEvent) => {
    const i = tabs.findIndex((x) => x.id === value);
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const tab = tabs[(next + tabs.length) % tabs.length];
    onChange(tab.id);
    list.current?.querySelector<HTMLElement>(`#${CSS.escape(tabId(tab.id))}`)?.focus();
  };
  return (
    <div className={s.tabs}>
      <div ref={list} className={s.tabList} role="tablist" aria-label={label} onKeyDown={onKey}>
        {tabs.map((x) => {
          const on = x.id === value;
          return (
            <button
              key={x.id}
              id={tabId(x.id)}
              type="button"
              role="tab"
              aria-selected={on}
              aria-controls={`${base}-panel`}
              tabIndex={on ? 0 : -1}
              className={s.tab}
              onClick={() => onChange(x.id)}
            >
              {x.icon && <x.icon size={16} aria-hidden />}
              {x.text}
            </button>
          );
        })}
      </div>
      <div id={`${base}-panel`} role="tabpanel" aria-labelledby={tabId(value)} className={s.tabPanel}>
        {children}
      </div>
    </div>
  );
}

/** Map name with a round radar thumbnail (decorative CSS background, not an <img>). */
export function MapBadge({ map }: { map: string }) {
  return (
    <span className={s.map}>
      <span className={s.mapThumb} style={{ backgroundImage: `url("${mapArt(map)}")` }} aria-hidden />
      {map.replace(/^de_/, "")}
    </span>
  );
}

/** W / L / D badge; the letter carries the result, the color repeats it. */
export function ResultBadge({ result, children }: { result: string; children: ReactNode }) {
  return <span className={cx(s.badge, result === "win" && s.win, result === "loss" && s.loss)}>{children}</span>;
}

/** A value inside a track filled to `pct` (0-100). */
export function Meter({ pct, children, tone }: { pct: number | null | undefined; children: ReactNode; tone?: Tone }) {
  const w = pct == null ? 0 : Math.max(0, Math.min(100, pct));
  return (
    <span className={s.meter}>
      <span className={s.meterFill} style={{ width: `${w}%` }} />
      <span className={tone === "better" ? s.good : tone === "worse" ? s.bad : undefined}>{children}</span>
    </span>
  );
}
