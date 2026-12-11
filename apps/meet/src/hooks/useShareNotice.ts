import { useCallback, useRef, useState } from 'react';

export type ShareNotice = 'stopped' | 'denied' | null;

/**
 * Turns "is the screen being shared?" into a friendly message.
 *  - 'stopped': sharing was on and went off without the customer pressing our Stop button
 *    (for example they clicked the browser's own "Stop sharing" bar).
 *  - 'denied': the browser refused, or the customer cancelled the picker.
 * Call sync(enabled) whenever the sharing state changes.
 */
export function useShareNotice() {
  const [notice, setNotice] = useState<ShareNotice>(null);
  const wasEnabled = useRef(false);
  const userStopped = useRef(false);

  const sync = useCallback((enabled: boolean) => {
    if (enabled) {
      setNotice(null);
    } else if (wasEnabled.current && !userStopped.current) {
      setNotice('stopped');
    }
    wasEnabled.current = enabled;
    userStopped.current = false;
  }, []);

  /** Call right before the customer's own click turns sharing off. */
  const markUserStop = useCallback(() => {
    userStopped.current = true;
  }, []);
  const markDenied = useCallback(() => setNotice('denied'), []);

  return { notice, sync, markUserStop, markDenied };
}

export const SHARE_NOTICE_TEXT: Record<Exclude<ShareNotice, null>, string> = {
  stopped: 'Screen sharing stopped. Maya cannot see your screen right now.',
  denied: 'Screen sharing did not start. Please choose a browser tab and press Share.',
};
