/**
 * DEVELOPMENT ONLY: open http://localhost:5173/dev/video-arrow
 * Shows the "backup arrow" screen with a pretend shared screen: a 1920x1080 picture (drawn on a
 * canvas and played as a video) with a bright green "New Invoice" button, and the arrow drawn on top
 * of it from the same 0-1 numbers the agent would send. Resize the window: the arrow must stay on
 * the green button. Not included in the production build.
 */
import { useEffect, useRef } from 'react';

import { ScreenShareView } from '@/room/ScreenShareView';
import type { Box } from '@/lib/videoArrowMath';

const WIDTH = 1920;
const HEIGHT = 1080;
// The button in picture pixels. Pure green, so a test can find it in a screenshot.
const BUTTON = { x: 1152, y: 594, width: 240, height: 64 };
export const PREVIEW_BOX: Box = [
  BUTTON.x / WIDTH,
  BUTTON.y / HEIGHT,
  BUTTON.width / WIDTH,
  BUTTON.height / HEIGHT,
];

function drawPage(context: CanvasRenderingContext2D): void {
  context.fillStyle = '#f2f4f8';
  context.fillRect(0, 0, WIDTH, HEIGHT);
  context.fillStyle = '#1d2a44';
  context.fillRect(0, 0, 260, HEIGHT);
  context.fillStyle = '#ffffff';
  context.font = '28px sans-serif';
  context.fillText('Dashboard', 40, 80);
  context.fillText('Sales', 40, 130);
  context.fillText('Reports', 40, 180);
  context.fillStyle = '#00ff00';
  context.fillRect(BUTTON.x, BUTTON.y, BUTTON.width, BUTTON.height);
  context.fillStyle = '#000000';
  context.fillText('New Invoice', BUTTON.x + 30, BUTTON.y + 42);
}

export default function VideoArrowPreview() {
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    const canvas = document.createElement('canvas');
    canvas.width = WIDTH;
    canvas.height = HEIGHT;
    const context = canvas.getContext('2d');
    const video = videoRef.current;
    if (!context || !video) return;
    // A moving pixel keeps frames flowing (a still canvas may not produce new video frames).
    let tick = 0;
    const timer = window.setInterval(() => {
      drawPage(context);
      context.fillStyle = tick++ % 2 ? '#e0e3ea' : '#f2f4f8';
      context.fillRect(WIDTH - 4, HEIGHT - 4, 4, 4);
    }, 150);
    video.srcObject = canvas.captureStream(10);
    void video.play().catch(() => undefined);
    return () => {
      window.clearInterval(timer);
      video.srcObject = null;
    };
  }, []);

  return (
    <div className="flex h-dvh flex-col p-6">
      <ScreenShareView
        video={<video ref={videoRef} muted playsInline autoPlay data-testid="preview-video" />}
        arrow={{ box: PREVIEW_BOX, label: 'Click here' }}
      />
    </div>
  );
}
