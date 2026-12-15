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
