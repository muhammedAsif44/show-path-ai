import { useRef, type ReactNode } from 'react';

import { VideoArrowOverlay } from '@/components/VideoArrowOverlay';
import { useShownVideo } from '@/hooks/useShownVideo';
import type { Box } from '@/lib/videoArrowMath';

export const VIDEO_ARROW_TIP =
  'Look here for arrows - or connect the Showpath Helper to see arrows on your real page.';

interface Props {
  /** The customer's own shared screen (a LiveKit <VideoTrack>). */
  video: ReactNode;
  /** The arrow to draw over it, or null between steps. */
  arrow: { box: Box; label: string; color?: string } | null;
  /** Maya's status, shown under the picture so it never covers the customer's screen. */
  status?: ReactNode;
  /** A "Connect Helper" button, if the Helper can still be connected. */
  action?: ReactNode;
}

/**
 * Used when the Helper extension is NOT connected: the customer's own shared screen is shown large
 * and the arrow is drawn on top of it. The video keeps its shape (object-contain); the overlay
 * finds where the picture really is, so black bars and window resizing do not move the arrow.
 */
export function ScreenShareView({ video, arrow, status, action }: Props) {
  const frameRef = useRef<HTMLDivElement>(null);
  const { frame, video: videoSize } = useShownVideo(frameRef);

  return (
    <section
      aria-label="Your shared screen with arrows"
      className="relative flex min-h-0 flex-1 flex-col overflow-hidden rounded-[2rem] bg-stage text-white"
    >
      <div
        ref={frameRef}
        data-testid="share-frame"
        className="relative min-h-0 flex-1 [&_video]:size-full [&_video]:object-contain"
      >
        {video}
        {arrow && (
          <VideoArrowOverlay
            box={arrow.box}
            label={arrow.label}
            color={arrow.color}
            frame={frame}
            video={videoSize}
          />
        )}
      </div>
      <div className="flex items-center justify-between gap-4 px-6 py-3 text-sm">
        {status}
        <p role="note" data-testid="video-arrow-tip" className="text-white/85">
          {VIDEO_ARROW_TIP}
        </p>
        {action}
      </div>
    </section>
  );
}
