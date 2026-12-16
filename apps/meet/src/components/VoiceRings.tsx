import { usePresenterName } from '@/lib/presenter';
import type { PresenterState } from '@/room/meetingState';
import { cn } from '@/lib/utils';

interface Props {
  state: PresenterState;
  className?: string;
}

/**
 * Maya's "face" when she has no video: a disc with three rings around it.
 * The rings do the talking: slow breathing = listening, quick pulses = speaking,
 * dashed and turning = thinking, coral = "your turn, click". The motion lives in index.css
 * and stops completely for people who asked their device to reduce motion.
 */
export function VoiceRings({ state, className }: Props) {
  const presenterName = usePresenterName();
  return (
    <div className={cn('rings', className)} data-state={state} aria-hidden="true">
      <span className="rings__ring" />
      <span className="rings__ring" />
      <span className="rings__ring" />
      <span className="rings__core">{presenterName.charAt(0)}</span>
    </div>
  );
}
