/**
 * Measures the frame a video sits in and the video's own size, so an overlay can be placed on
 * top of the real picture. Both change: the window is resized, and a shared screen can switch
 * size (for example from a small picture to a sharp one a moment after it starts).
 */
import { useEffect, useState, type RefObject } from 'react';

import type { Size } from '@/lib/videoArrowMath';

const UNKNOWN: Size = { width: 0, height: 0 };

export function useShownVideo(frameRef: RefObject<HTMLElement | null>): {
  frame: Size;
  video: Size;
} {
  const [frame, setFrame] = useState<Size>(UNKNOWN);
  const [video, setVideo] = useState<Size>(UNKNOWN);

  useEffect(() => {
    const element = frameRef.current;
    if (!element) return;

    const measureFrame = () =>
      setFrame((old) => {
        const next = { width: element.clientWidth, height: element.clientHeight };
        return old.width === next.width && old.height === next.height ? old : next;
      });
    const measureVideo = () => {
      const tag = element.querySelector('video');
      if (!tag) return;
      setVideo((old) =>
        old.width === tag.videoWidth && old.height === tag.videoHeight
          ? old
          : { width: tag.videoWidth, height: tag.videoHeight },
      );
    };
    const measureAll = () => {
      measureFrame();
      measureVideo();
    };

    measureAll();
    const resize = new ResizeObserver(measureAll);
    resize.observe(element);

    // The <video> tag is created by LiveKit after we mount: watch for it, and for size changes.
    const watched = new Set<HTMLVideoElement>();
    const attach = () => {
      const tag = element.querySelector('video');
      if (tag && !watched.has(tag)) {
        watched.add(tag);
        tag.addEventListener('loadedmetadata', measureVideo);
        tag.addEventListener('resize', measureVideo);
        measureVideo();
      }
    };
    attach();
    const mutations = new MutationObserver(attach);
    mutations.observe(element, { childList: true, subtree: true });

    return () => {
      resize.disconnect();
      mutations.disconnect();
      for (const tag of watched) {
        tag.removeEventListener('loadedmetadata', measureVideo);
        tag.removeEventListener('resize', measureVideo);
      }
    };
  }, [frameRef]);

  return { frame, video };
}
