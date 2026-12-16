import type { CSSProperties } from 'react';
import { layoutArrow, type Box, type Side, type Size } from '@/lib/videoArrowMath';

interface Props {
  /** [x, y, width, height] as 0-1 of the shared picture (from the agent's arrow.show). */
  box: Box;
  label: string;
  /** The company's arrow colour. Missing = coral. */
  color?: string;
  /** Size of the frame the video sits in (pixels). */
  frame: Size;
  /** Size of the video picture itself (pixels). */
  video: Size;
}

/** How to turn the arrow (drawn pointing right) so it points at the element from `side`. */
const ROTATE: Record<Side, number> = { left: 0, right: 180, top: 90, bottom: 270 };
const PLACE: Record<Side, string> = {
  left: 'translateY(-50%)',
  right: 'translateY(-50%)',
  top: 'translateX(-50%)',
  bottom: 'translateX(-50%)',
};

/**
 * The coral arrow, glowing outline and label drawn over the shared-screen video.
 * It ignores the mouse. Coral means "your turn, click".
 */
export function VideoArrowOverlay({ box, label, color, frame, video }: Props) {
  const layout = layoutArrow(box, frame, video, label);
  if (layout === null) return null;
  const { outline, side, anchor } = layout;
  const vertical = side === 'top' || side === 'bottom';
  const arrow = (
    <svg
      viewBox="0 0 48 48"
      aria-hidden="true"
      className="size-11 shrink-0 drop-shadow-md motion-safe:animate-bounce"
      style={{ rotate: `${ROTATE[side]}deg` }}
    >
      <path
        d="M4 18h24V8l16 16-16 16V30H4z"
        fill="var(--coral)"
        stroke="#fff"
        strokeWidth="3"
        strokeLinejoin="round"
      />
    </svg>
  );
  const text = (
    <span className="max-w-64 truncate rounded-full bg-coral px-3 py-1.5 text-sm font-semibold text-foreground shadow-lg">
      {label}
    </span>
  );
  const first = side === 'left' || side === 'top' ? text : arrow;
  const second = side === 'left' || side === 'top' ? arrow : text;

  return (
    <div
      data-testid="video-arrow"
      data-side={side}
      style={color ? ({ '--coral': color } as CSSProperties) : undefined}
      className="pointer-events-none absolute inset-0 overflow-hidden"
    >
      <div
        data-testid="video-arrow-outline"
        className="absolute box-border rounded-lg border-[3px] border-coral shadow-[0_0_0_4px_rgba(255,107,74,0.28),0_0_18px_6px_rgba(255,107,74,0.55)] motion-safe:animate-pulse"
        style={{
          left: outline.x,
          top: outline.y,
          width: outline.width,
          height: outline.height,
        }}
      />
      <div
        data-testid="video-arrow-pointer"
        className={`absolute flex items-center gap-1.5 ${vertical ? 'flex-col' : 'flex-row'}`}
        style={{ ...anchor, transform: PLACE[side] }}
      >
        {first}
        {second}
      </div>
    </div>
  );
}
