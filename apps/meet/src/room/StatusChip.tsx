import { Brain, Ear, Eye, MousePointerClick, Volume2, type LucideIcon } from 'lucide-react';

import { cn } from '@/lib/utils';
import type { PresenterState } from '@/room/meetingState';

const LABELS: Record<PresenterState, { text: string; icon: LucideIcon }> = {
  listening: { text: 'Listening', icon: Ear },
  thinking: { text: 'Thinking', icon: Brain },
  looking: { text: 'Looking at your screen', icon: Eye },
  speaking: { text: 'Speaking', icon: Volume2 },
  waiting_click: { text: 'Waiting for your click', icon: MousePointerClick },
};

interface Props {
  state: PresenterState;
  /** False until the AI agent has joined the room. */
  agentJoined: boolean;
}

/** One short phrase that says what Maya is doing. Screen readers hear changes politely. */
export function StatusChip({ state, agentJoined }: Props) {
  const { text, icon: Icon } = agentJoined ? LABELS[state] : { text: 'Maya is joining', icon: Ear };
  const urgent = agentJoined && state === 'waiting_click';
  return (
    <span
      role="status"
      data-testid="status-chip"
      className={cn(
        'inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-medium',
        urgent
          ? 'border-coral bg-coral text-foreground' // ink on coral: 6.5 to 1
          : 'border-white/20 bg-white/10 text-white',
      )}
    >
      <Icon className="size-4" aria-hidden="true" />
      {text}
    </span>
  );
}
