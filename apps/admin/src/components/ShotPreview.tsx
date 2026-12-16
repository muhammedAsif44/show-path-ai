/** A page screenshot with the arrow drawn on it. In draw mode you drag a box over a button. */
import { useRef, useState, type PointerEvent } from 'react';

import type { Box } from '@/lib/types';

const clamp = (n: number) => Math.min(1, Math.max(0, n));
const pct = (n: number) => `${n * 100}%`;

export function ShotPreview({
  src,
  box,
  label,
  color = '#FF6B4A',
  onDraw,
}: {
  src: string;
  box?: Box | null;
  label?: string;
  color?: string;
  onDraw?: (box: Box) => void;
}) {
  const area = useRef<HTMLDivElement>(null);
  const start = useRef<{ x: number; y: number } | null>(null);
  const [drag, setDrag] = useState<Box | null>(null);

  const point = (e: PointerEvent) => {
    const r = area.current!.getBoundingClientRect();
    return { x: clamp((e.clientX - r.left) / r.width), y: clamp((e.clientY - r.top) / r.height) };
  };
  const boxTo = (e: PointerEvent): Box => {
    const a = start.current!;
    const b = point(e);
    return {
      x: Math.min(a.x, b.x),
      y: Math.min(a.y, b.y),
      w: Math.abs(a.x - b.x),
      h: Math.abs(a.y - b.y),
    };
  };
  const shown = drag ?? box;
  const above = !!shown && shown.y > 0.1; // the label goes below a button at the very top

  return (
    <div
      ref={area}
      className={`relative select-none overflow-hidden rounded-lg border border-ink/15 ${onDraw ? 'cursor-crosshair touch-none' : ''}`}
      onPointerDown={(e) => {
        if (!onDraw) return;
        start.current = point(e);
        e.currentTarget.setPointerCapture(e.pointerId);
      }}
      onPointerMove={(e) => start.current && setDrag(boxTo(e))}
      onPointerUp={(e) => {
        if (!start.current) return;
        const done = boxTo(e);
        start.current = null;
        setDrag(null);
        if (done.w > 0.005 && done.h > 0.005) onDraw?.(done);
      }}
    >
      <img src={src} alt="Page screenshot" className="block w-full" draggable={false} />
      {shown && (
        <>
          <div
            data-testid="preview-box"
            className="pointer-events-none absolute rounded border-[3px]"
            style={{
              left: pct(shown.x),
              top: pct(shown.y),
              width: pct(shown.w),
              height: pct(shown.h),
              borderColor: color,
            }}
          />
          <p
            className="pointer-events-none absolute whitespace-nowrap rounded-full px-2 text-xs font-semibold text-ink"
            style={{
              background: color,
              top: pct(above ? shown.y : shown.y + shown.h),
              left: pct(Math.min(shown.x, 0.8)),
              transform: above ? 'translateY(-130%)' : 'translateY(30%)',
            }}
          >
            {above ? '↓' : '↑'} {label ?? 'Click here'}
          </p>
        </>
      )}
    </div>
  );
}
