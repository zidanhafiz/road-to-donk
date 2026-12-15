// Fixed geometry of the OBS views: everything is laid out for a 1920x1080 browser source.

export const STAGE = { width: 1920, height: 1080 } as const;

/** Height of the replay overlay bar above the radar (round, clock, ghost line, legend). */
export const REPLAY_BAR_PX = 104;
/** Space kept free below the radar. */
export const REPLAY_BOTTOM_PX = 12;

export interface Size {
  width: number;
  height: number;
}

/** Largest size of `content` that fits in `box` with its aspect ratio kept (whole pixels, may scale up). */
export function fitSize(content: Size, box: Size): Size {
  if (content.width <= 0 || content.height <= 0 || box.width <= 0 || box.height <= 0) return { width: 0, height: 0 };
  const s = Math.min(box.width / content.width, box.height / content.height);
  return { width: Math.floor(content.width * s), height: Math.floor(content.height * s) };
}

/** Box the radar canvas is fitted into on the replay stage: full width, below the overlay bar. */
export const REPLAY_RADAR_BOX: Size = {
  width: STAGE.width,
  height: STAGE.height - REPLAY_BAR_PX - REPLAY_BOTTOM_PX,
};

/** Height of the Game Review strip under the radar (?eval=1 chart and/or ?moments=1 marks), gap included. */
export const REPLAY_REVIEW_PX = { chart: 64, marks: 30 } as const;

/** The radar box with room for the review strip under it (nothing taken when neither part is shown). */
export function replayRadarBox(chart: boolean, marks: boolean): Size {
  const strip = (chart ? REPLAY_REVIEW_PX.chart : 0) + (marks ? REPLAY_REVIEW_PX.marks : 0);
  return { width: REPLAY_RADAR_BOX.width, height: REPLAY_RADAR_BOX.height - strip };
}

// --- chart views (/obs/progress, /obs/vs-donk) ------------------------------------------------------
// Fixed boxes, mirrored by the CSS of those views: stage padding, a header, panels with a title row.

export const PAGE = {
  padX: 64,
  padY: 48,
  header: 132,
  gap: 24,
  panelPadX: 28,
  panelPadY: 20,
  panelTitle: 44,
} as const;

/** Width and height of the area below the header. */
export const BODY: Size = {
  width: STAGE.width - 2 * PAGE.padX,
  height: STAGE.height - 2 * PAGE.padY - PAGE.header - PAGE.gap,
};

/** Chart area inside a panel of the given outer size (panel padding and title row taken off). */
export function panelChart(panel: Size): Size {
  return {
    width: Math.max(0, panel.width - 2 * PAGE.panelPadX),
    height: Math.max(0, panel.height - 2 * PAGE.panelPadY - PAGE.panelTitle),
  };
}

/** Share of the body height for the main progress chart when smaller charts sit below it. */
export const PROGRESS_MAIN_SHARE = 0.58;

/**
 * Panels of /obs/progress: the main metric chart, and below it 0-2 smaller panels side by side
 * (the death-cause chart from ?tag=, the Elo chart when FACEIT Elo exists). Outer panel sizes.
 */
export function progressPanels(secondary: number): { main: Size; small: Size | null } {
  if (secondary <= 0) return { main: BODY, small: null };
  const mainH = Math.round(BODY.height * PROGRESS_MAIN_SHARE);
  const n = Math.min(2, secondary);
  return {
    main: { width: BODY.width, height: mainH },
    small: { width: Math.floor((BODY.width - (n - 1) * PAGE.gap) / n), height: BODY.height - mainH - PAGE.gap },
  };
}

/** Height of the death-cause table at the bottom of /obs/vs-donk. */
export const VS_TABLE_PX = 236;

/** One of the four mechanics panels of /obs/vs-donk (2 x 2 above the death-cause table). Outer size. */
export const VS_PANEL: Size = {
  width: Math.floor((BODY.width - PAGE.gap) / 2),
  height: Math.floor((BODY.height - VS_TABLE_PX - 2 * PAGE.gap) / 2),
};

/** Size a chart is drawn at so that, scaled up by `scale`, it fills `box` (whole pixels). */
export function innerSize(box: Size, scale: number): Size {
  return { width: Math.floor(box.width / scale), height: Math.floor(box.height / scale) };
}
