import { LoaderCircle } from 'lucide-react';

export type LinkState = 'connecting' | 'reconnecting' | 'ok';

/** A bar across the top while we are connecting or have lost the connection. Nothing when all is fine. */
export function ReconnectBanner({ state }: { state: LinkState }) {
  if (state === 'ok') return null;
  const text =
    state === 'reconnecting'
      ? 'Reconnecting. Your meeting is still open, please wait a moment.'
      : 'Connecting to your meeting';
  return (
    <div
      role="status"
      data-testid="reconnect-banner"
      className="flex items-center justify-center gap-3 bg-foreground px-4 py-2.5 text-sm font-medium text-white"
    >
      <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      {text}
    </div>
  );
}
