/**
 * The maths for drawing an arrow over the shared-screen video.
 *
 * The agent sends a box as numbers from 0 to 1: [x, y, width, height], a SHARE of the shared
 * picture (0.5 = half way across). The picture and the window have different sizes, so we:
 *   1. work out where the video really is inside its frame (it keeps its shape, so a wide video in
 *      a tall frame has empty bars above and below it: "letterbox"; a tall video in a wide frame
 *      has bars left and right: "pillarbox"), and
 *   2. multiply the 0-1 numbers by the size the video is SHOWN at, and add the bars' offset.
 *
 * Example: video 1920x1080 in a frame 800x600. It is shown 800 wide and 450 high (same shape),
 * so there is a 75 px bar above and below. The box [0.5, 0.5, 0.1, 0.05] becomes
 * x = 0.5 x 800 = 400, y = 75 + 0.5 x 450 = 300, width = 80, height = 22.5.
 * If the window is resized only the frame size changes, so the arrow stays on the button.
 */

export interface Size {
  width: number;
  height: number;
}

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** [x, y, width, height], each from 0 to 1. */
export type Box = readonly [number, number, number, number];

export type Side = 'left' | 'right' | 'top' | 'bottom';

/** Space between the element and the arrow tip, and between the arrow and the frame edge (px). */
export const GAP = 12;
export const EDGE = 8;
/** How much room the arrow plus its label need beside the element (px). */
export const NEEDS_SIDE = 170;
export const NEEDS_VERTICAL = 70;

const isUsable = (size: Size): boolean =>
  Number.isFinite(size.width) && Number.isFinite(size.height) && size.width > 0 && size.height > 0;

const clamp = (value: number, min: number, max: number): number =>
  Math.min(max, Math.max(min, value));

/**
 * Where a video of size `video` is drawn inside `frame` when it keeps its shape and is as big as
 * possible (CSS object-fit: contain). Null if either size is not usable yet.
 */
export function containRect(frame: Size, video: Size): Rect | null {
  if (!isUsable(frame) || !isUsable(video)) return null;
  const scale = Math.min(frame.width / video.width, frame.height / video.height);
  const width = video.width * scale;
  const height = video.height * scale;
  return { x: (frame.width - width) / 2, y: (frame.height - height) / 2, width, height };
}

/** A 0-1 box turned into pixels inside the frame, given where the video is shown. */
export function boxToRect(box: Box, shown: Rect): Rect {
  const x = clamp(box[0], 0, 1);
  const y = clamp(box[1], 0, 1);
  const right = clamp(box[0] + box[2], 0, 1);
  const bottom = clamp(box[1] + box[3], 0, 1);
  return {
    x: shown.x + x * shown.width,
    y: shown.y + y * shown.height,
    width: Math.max(0, right - x) * shown.width,
    height: Math.max(0, bottom - y) * shown.height,
  };
}

/** The side of the element with the most free room (left is preferred, it reads naturally). */
export function chooseSide(target: Rect, frame: Size, sideNeeds = NEEDS_SIDE): Side {
  const room: Record<Side, number> = {
    left: target.x,
    right: frame.width - (target.x + target.width),
    top: target.y,
    bottom: frame.height - (target.y + target.height),
  };
  const needs: Record<Side, number> = {
    left: sideNeeds,
    right: sideNeeds,
    top: NEEDS_VERTICAL,
    bottom: NEEDS_VERTICAL,
  };
  const order: Side[] = ['left', 'top', 'right', 'bottom'];
  const fits = order.find((side) => room[side] >= needs[side]);
  if (fits) return fits;
  return order.reduce((best, side) => (room[side] > room[best] ? side : best));
}

export interface ArrowLayout {
  /** The coral outline around the element (4 px bigger on every side). */
  outline: Rect;
  side: Side;
  /** CSS anchors for the arrow + label block, relative to the frame. Only two are set. */
  anchor: { left?: number; right?: number; top?: number; bottom?: number };
}

/** Everything the overlay needs to draw, or null if the video's size is not known yet. */
/** Room needed beside the element for the arrow and a label of this many letters (px). */
export function sideNeedsFor(label: string): number {
  const labelWidth = Math.min(256, label.length * 9 + 24); // the label is cut off at 256 px
  return Math.max(NEEDS_SIDE, labelWidth + 44 + GAP + EDGE);
}

export function layoutArrow(
  box: Box,
  frame: Size,
  video: Size,
  label = '',
): ArrowLayout | null {
  const shown = containRect(frame, video);
  if (shown === null) return null;
  const target = boxToRect(box, shown);
  const outline = {
    x: target.x - 4,
    y: target.y - 4,
    width: target.width + 8,
    height: target.height + 8,
  };
  const side = chooseSide(target, frame, sideNeedsFor(label));
  const centreX = clamp(target.x + target.width / 2, EDGE, Math.max(EDGE, frame.width - EDGE));
  const centreY = clamp(target.y + target.height / 2, EDGE, Math.max(EDGE, frame.height - EDGE));
  switch (side) {
    case 'left':
      return { outline, side, anchor: { right: frame.width - (target.x - GAP), top: centreY } };
    case 'right':
      return { outline, side, anchor: { left: target.x + target.width + GAP, top: centreY } };
    case 'top':
      return { outline, side, anchor: { left: centreX, bottom: frame.height - (target.y - GAP) } };
    case 'bottom':
      return { outline, side, anchor: { left: centreX, top: target.y + target.height + GAP } };
  }
}
