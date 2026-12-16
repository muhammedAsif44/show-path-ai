/** The checks on the "Check my laptop" page. Each one only looks; nothing is recorded. */
import { HELPER_EXTENSION_ID } from '@/lib/config';
import { browserSupportsHelper, openHelperPort } from '@/lib/helperBridge';

export interface Env {
  userAgent: string;
  mediaDevices?: { getDisplayMedia?: unknown; getUserMedia?: unknown };
}

export const isPhone = (userAgent: string): boolean =>
  /Android|iPhone|iPad|iPod|Mobile/i.test(userAgent);

/** Chrome and Edge on a laptop can use the Helper; other browsers can still talk and share. */
export const isChromium = (userAgent: string): boolean =>
  /Chrome|Chromium|Edg\//.test(userAgent) && !/OPR\//.test(userAgent);

export const canShareScreen = (env: Env): boolean =>
  typeof env.mediaDevices?.getDisplayMedia === 'function';

/** How loud the microphone is, 0 to 1, from raw samples (128 = silence). */
export function level(samples: Uint8Array): number {
  let sum = 0;
  for (const sample of samples) sum += ((sample - 128) / 128) ** 2;
  return Math.min(1, Math.sqrt(sum / Math.max(1, samples.length)) * 4);
}

export type HelperCheck = 'installed' | 'missing' | 'unknown';

/** The extension is installed if the connection to it stays open for a moment. */
export function checkHelper(waitMs = 800): Promise<HelperCheck> {
  if (HELPER_EXTENSION_ID === '' || !browserSupportsHelper()) {
    return Promise.resolve(HELPER_EXTENSION_ID === '' ? 'unknown' : 'missing');
  }
  return new Promise((resolve) => {
    let done = false;
    const finish = (result: HelperCheck) => {
      if (done) return;
      done = true;
      resolve(result);
    };
    const port = openHelperPort(
      HELPER_EXTENSION_ID,
      () => finish('installed'),
      () => finish('missing'),
    );
    if (!port) return finish('missing');
    window.setTimeout(() => {
      finish('installed');
      port.close();
    }, waitMs);
  });
}
