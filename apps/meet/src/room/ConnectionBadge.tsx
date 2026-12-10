import { Wifi, WifiHigh, WifiLow, WifiOff, type LucideIcon } from 'lucide-react';

import { cn } from '@/lib/utils';

export type Quality = 'excellent' | 'good' | 'poor' | 'lost' | 'unknown';

const VIEW: Record<Quality, { text: string; icon: LucideIcon; className: string }> = {
  excellent: { text: 'Connection is excellent', icon: Wifi, className: 'text-mint-text' },
  good: { text: 'Connection is good', icon: WifiHigh, className: 'text-mint-text' },
  poor: { text: 'Connection is weak', icon: WifiLow, className: 'text-foreground' },
  lost: { text: 'Connection lost', icon: WifiOff, className: 'text-destructive' },
  unknown: { text: 'Checking connection', icon: WifiLow, className: 'text-muted-foreground' },
};

/** Connection quality: an icon plus words, never colour alone. */
export function ConnectionBadge({ quality }: { quality: Quality }) {
  const { text, icon: Icon, className } = VIEW[quality];
  return (
    <span
      data-testid="connection-quality"
      className={cn('inline-flex items-center gap-2 text-sm font-medium', className)}
    >
      <Icon className="size-5" aria-hidden="true" />
      <span>{text}</span>
    </span>
  );
}
