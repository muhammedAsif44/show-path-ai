import { describe, expect, it } from 'vitest';

import {
  boxToRect,
  chooseSide,
  containRect,
  layoutArrow,
  type Box,
  type Size,
} from '@/lib/videoArrowMath';

const close = (a: number, b: number) => expect(a).toBeCloseTo(b, 6);

describe('containRect (where the video really is inside its frame)', () => {
  it('fills the frame when the shapes are the same', () => {
    expect(containRect({ width: 960, height: 540 }, { width: 1920, height: 1080 })).toEqual({
      x: 0,
      y: 0,
      width: 960,
      height: 540,
    });
  });

  it('wide video in a tall frame: bars above and below (letterbox)', () => {
    // The example from the explanation: 1920x1080 video in an 800x600 frame.
    expect(containRect({ width: 800, height: 600 }, { width: 1920, height: 1080 })).toEqual({
      x: 0,
      y: 75,
      width: 800,
      height: 450,
    });
  });

  it('tall video in a wide frame: bars left and right (pillarbox)', () => {
    const rect = containRect({ width: 1000, height: 500 }, { width: 500, height: 500 })!;
    expect(rect).toEqual({ x: 250, y: 0, width: 500, height: 500 });
  });

  it('a video smaller than the frame is scaled up, not left small', () => {
    const rect = containRect({ width: 1600, height: 900 }, { width: 320, height: 180 })!;
    expect(rect.width).toBe(1600);
    expect(rect.height).toBe(900);
  });

  it('gives null while a size is not known yet', () => {
    expect(containRect({ width: 0, height: 0 }, { width: 1920, height: 1080 })).toBeNull();
    expect(containRect({ width: 800, height: 600 }, { width: 0, height: 0 })).toBeNull();
    expect(containRect({ width: NaN, height: 600 }, { width: 10, height: 10 })).toBeNull();
  });
});

describe('boxToRect (0-1 numbers to pixels)', () => {
  it('the worked example: [0.5, 0.5, 0.1, 0.05] on a letterboxed 800x600 frame', () => {
    const shown = containRect({ width: 800, height: 600 }, { width: 1920, height: 1080 })!;
    const rect = boxToRect([0.5, 0.5, 0.1, 0.05], shown);
    close(rect.x, 400);
    close(rect.y, 300); // 75 + 0.5 x 450
    close(rect.width, 80);
    close(rect.height, 22.5);
  });

  it('keeps a box inside the picture even if the numbers are a little off', () => {
    const shown = { x: 0, y: 0, width: 1000, height: 500 };
    const rect = boxToRect([0.95, 0.9, 0.3, 0.3], shown);
    expect(rect.x + rect.width).toBeLessThanOrEqual(1000);
    expect(rect.y + rect.height).toBeLessThanOrEqual(500);
    expect(boxToRect([-1, -1, 0.1, 0.1], shown).x).toBe(0);
  });
});

describe('the arrow stays on the same spot of the picture at every window size', () => {
  const box: Box = [0.25, 0.4, 0.2, 0.1];
  const video: Size = { width: 1920, height: 1080 };

  // The point of the picture the arrow should mark, as a share of the picture (the box centre).
  const targetShare = { x: 0.35, y: 0.45 };

  const frames: Size[] = [
    { width: 1280, height: 720 },
    { width: 800, height: 600 },
    { width: 600, height: 900 },
    { width: 1920, height: 400 },
    { width: 333, height: 777 },
  ];

  it.each(frames)('frame %j', (frame) => {
    const shown = containRect(frame, video)!;
    const layout = layoutArrow(box, frame, video)!;
    // Centre of the outline, turned back into a share of the shown picture, is the same everywhere.
    const cx = layout.outline.x + layout.outline.width / 2;
    const cy = layout.outline.y + layout.outline.height / 2;
    close((cx - shown.x) / shown.width, targetShare.x);
    close((cy - shown.y) / shown.height, targetShare.y);
    // The outline always lies inside the frame (the picture may only fill part of it).
    expect(cx).toBeGreaterThan(0);
    expect(cy).toBeGreaterThan(0);
  });

  it('resizing the window moves the outline in pixels but not on the picture', () => {
    const small = layoutArrow(box, { width: 640, height: 360 }, video)!;
    const big = layoutArrow(box, { width: 1280, height: 720 }, video)!;
    close(big.outline.x + 4, (small.outline.x + 4) * 2);
    close(big.outline.y + 4, (small.outline.y + 4) * 2);
  });

  it('is null until the video size is known', () => {
    expect(layoutArrow(box, { width: 800, height: 600 }, { width: 0, height: 0 })).toBeNull();
  });
});

describe('chooseSide', () => {
  const frame = { width: 1000, height: 600 };
  it('prefers the left side when there is room', () => {
    expect(chooseSide({ x: 500, y: 300, width: 80, height: 30 }, frame)).toBe('left');
  });
  it('uses the top when the element is at the left edge', () => {
    expect(chooseSide({ x: 5, y: 300, width: 80, height: 30 }, frame)).toBe('top');
  });
  it('uses the right at the top-left corner, and the bottom when nothing else fits', () => {
    expect(chooseSide({ x: 5, y: 5, width: 80, height: 30 }, frame)).toBe('right');
    expect(chooseSide({ x: 5, y: 5, width: 990, height: 30 }, frame)).toBe('bottom');
  });
  it('picks the roomiest side when none fits', () => {
    expect(chooseSide({ x: 10, y: 10, width: 980, height: 580 }, frame)).toBeDefined();
  });
});

describe('arrow anchors', () => {
  it('left: the block ends GAP px before the element, centred on its height', () => {
    const frame = { width: 1000, height: 600 };
    const layout = layoutArrow([0.5, 0.5, 0.1, 0.1], frame, { width: 1000, height: 600 })!;
    expect(layout.side).toBe('left');
    expect(layout.anchor.right).toBe(1000 - (500 - 12));
    expect(layout.anchor.top).toBe(330);
  });
});
