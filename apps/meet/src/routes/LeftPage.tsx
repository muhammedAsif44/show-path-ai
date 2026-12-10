import { useLocation, useNavigate } from 'react-router';

import { Button } from '@/components/ui/button';
import type { Outcome } from '@/lib/disconnect';

interface LeftState {
  outcome?: Outcome;
  meetingId?: string;
}

const TEXT: Record<Outcome, { title: string; body: string }> = {
  left: {
    title: 'You left the meeting',
    body: 'To come back, open your invite link again. You will return to the same meeting.',
  },
  ended: {
    title: 'The meeting has ended',
    body: 'Thank you for joining. You can close this tab.',
  },
  elsewhere: {
    title: 'You joined from another tab or device',
    body: 'A meeting can only be open in one place. Close the other one, or rejoin here instead.',
  },
  lost: {
    title: 'We lost the connection',
    body: 'Your meeting may still be open. Try to rejoin. If it keeps failing, open your invite link again.',
  },
};

/** /left: shown after leaving, or when the connection could not be kept. */
export function LeftPage() {
  const state = (useLocation().state as LeftState | null) ?? {};
  const navigate = useNavigate();
  const outcome = state.outcome ?? 'left';
  const { title, body } = TEXT[outcome];
  const canRejoin = (outcome === 'lost' || outcome === 'elsewhere') && state.meetingId;

  return (
    <main className="mx-auto grid min-h-dvh max-w-md place-items-center px-6 text-center">
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="text-muted-foreground">{body}</p>
        {canRejoin && (
          <Button
            size="lg"
            className="h-12 rounded-xl px-6 text-base"
            onClick={() => void navigate(`/m/${state.meetingId}`, { replace: true })}
          >
            Rejoin meeting
          </Button>
        )}
      </div>
    </main>
  );
}
