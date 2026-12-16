import { Puzzle } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { HELPER_INSTALL_URL, PRODUCT_DOMAIN } from '@/lib/config';
import type { UseHelper } from '@/hooks/useHelper';
import { cn } from '@/lib/utils';

export type HelperView = Pick<UseHelper, 'phase' | 'state' | 'connect'>;

/** What to tell the customer, and whether the step is done. Words, never colour alone. */
export function describeHelper({ phase, state }: Pick<HelperView, 'phase' | 'state'>): {
  text: string;
  hint: string | null;
  ready: boolean;
} {
  switch (phase) {
    case 'unavailable':
      return { text: 'Helper not available', hint: null, ready: false };
    case 'not_installed':
      return {
        text: 'Helper not installed',
        hint: 'Install the Showpath Helper extension in Chrome, then press Connect Helper again.',
        ready: false,
      };
    case 'idle':
      return { text: 'Helper not connected', hint: null, ready: false };
    case 'connecting':
      return { text: 'Connecting Helper', hint: null, ready: false };
    case 'connected':
      if (!state?.permitted)
        return {
          text: 'Helper needs your permission',
          hint: `Click the Showpath Helper icon in the Chrome toolbar and press Allow for ${PRODUCT_DOMAIN}.`,
          ready: false,
        };
      if (!state.product_tab_found)
        return {
          text: 'Helper waiting for the product tab',
          hint: `Open ${PRODUCT_DOMAIN} in another tab and share that tab.`,
          ready: false,
        };
      return { text: 'Helper ready', hint: null, ready: true };
  }
}

/** The Helper's status and the "Connect Helper" button, shown in the room header. */
export function HelperStatus({ helper }: { helper: HelperView }) {
  if (helper.phase === 'unavailable') return null;
  const { text, ready } = describeHelper(helper);
  const canConnect = helper.phase === 'idle' || helper.phase === 'not_installed';

  return (
    <div className="flex items-center gap-3" data-testid="helper-status">
      <span
        role="status"
        className={cn(
          'inline-flex items-center gap-2 text-sm font-medium',
          ready ? 'text-mint-text' : 'text-foreground',
        )}
      >
        <Puzzle className="size-5" aria-hidden="true" />
        {text}
      </span>
      {canConnect && (
        <Button size="sm" variant="outline" onClick={helper.connect}>
          Connect Helper
        </Button>
      )}
      {helper.phase === 'not_installed' && HELPER_INSTALL_URL && (
        <a
          href={HELPER_INSTALL_URL}
          target="_blank"
          rel="noreferrer"
          className="text-sm font-medium text-primary underline"
        >
          Get the Helper
        </a>
      )}
    </div>
  );
}

/** The longer instruction, shown under the header when the customer has a step to do. */
export function helperHint(helper: Pick<HelperView, 'phase' | 'state'>): string | null {
  return describeHelper(helper).hint;
}
