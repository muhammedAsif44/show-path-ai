import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { VideoArrowOverlay } from '@/components/VideoArrowOverlay';

const px = (value: string) => Number.parseFloat(value);

describe('VideoArrowOverlay', () => {
  it('draws the outline on the button, correcting for black bars', () => {
    // 1920x1080 video in an 800x600 frame: 75 px bar above and below.
    render(
      <VideoArrowOverlay
        box={[0.5, 0.5, 0.1, 0.05]}
        label="Click here"
        frame={{ width: 800, height: 600 }}
        video={{ width: 1920, height: 1080 }}
      />,
    );
    const outline = screen.getByTestId('video-arrow-outline');
    expect(px(outline.style.left)).toBeCloseTo(396); // 400 - 4
    expect(px(outline.style.top)).toBeCloseTo(296); // 75 + 225 - 4
    expect(px(outline.style.width)).toBeCloseTo(88); // 80 + 8
    expect(px(outline.style.height)).toBeCloseTo(30.5); // 22.5 + 8
    expect(screen.getByText('Click here')).toBeInTheDocument();
  });

  it('moves with the frame size (a resize) but stays on the same part of the picture', () => {
    const { rerender } = render(
      <VideoArrowOverlay
        box={[0.5, 0.5, 0.1, 0.05]}
        label="Here"
        frame={{ width: 800, height: 600 }}
        video={{ width: 1920, height: 1080 }}
      />,
    );
    rerender(
      <VideoArrowOverlay
        box={[0.5, 0.5, 0.1, 0.05]}
        label="Here"
        frame={{ width: 1600, height: 1200 }}
        video={{ width: 1920, height: 1080 }}
      />,
    );
    const outline = screen.getByTestId('video-arrow-outline');
    expect(px(outline.style.left)).toBeCloseTo(796); // 800 - 4
    expect(px(outline.style.top)).toBeCloseTo(596); // 150 + 450 - 4
  });

  it('points at the element from the roomiest side and ignores the mouse', () => {
    render(
      <VideoArrowOverlay
        box={[0.5, 0.5, 0.1, 0.1]}
        label="Here"
        frame={{ width: 1000, height: 600 }}
        video={{ width: 1000, height: 600 }}
      />,
    );
    const overlay = screen.getByTestId('video-arrow');
    expect(overlay.dataset.side).toBe('left');
    expect(overlay.className).toContain('pointer-events-none');
  });

  it('draws nothing until the video size is known', () => {
    render(
      <VideoArrowOverlay
        box={[0.5, 0.5, 0.1, 0.1]}
        label="Here"
        frame={{ width: 800, height: 600 }}
        video={{ width: 0, height: 0 }}
      />,
    );
    expect(screen.queryByTestId('video-arrow')).toBeNull();
  });
});
