import type { ReactNode } from 'react';

interface Props {
  name: string;
  /** The customer's camera picture, or null when the camera is off. */
  video: ReactNode | null;
}

/** The customer's own small tile: camera if it is on, otherwise their initial. */
export function SelfTile({ name, video }: Props) {
  const initial = name.trim().charAt(0).toUpperCase() || 'Y';
  return (
    <div
      aria-label="Your camera"
      className="grid aspect-video place-items-center overflow-hidden rounded-2xl border border-white/25 bg-white/10 backdrop-blur [&_video]:size-full [&_video]:-scale-x-100 [&_video]:object-cover"
    >
      {video ?? (
        <div className="text-center">
          <span
            aria-hidden="true"
            className="mx-auto grid size-10 place-items-center rounded-full bg-white/20 text-lg font-semibold"
          >
            {initial}
          </span>
          <p className="mt-1 text-xs text-white/80">Camera is off</p>
        </div>
      )}
    </div>
  );
}
