import type { ReactNode } from 'react';

import { VoiceRings } from '@/components/VoiceRings';
import { usePresenterName } from '@/lib/presenter';
import { StatusChip } from '@/room/StatusChip';
import type { PresenterState } from '@/room/meetingState';

interface Props {
  state: PresenterState;
  agentJoined: boolean;
  /** Maya's video (an avatar), if she has one. Otherwise the voice rings are shown. */
  video?: ReactNode;
  /** The customer's own small tile. */
  selfTile: ReactNode;
}

/** The big dark stage. Maya is the one expressive thing on the page. */
export function Stage({ state, agentJoined, video, selfTile }: Props) {
  const presenterName = usePresenterName();
  return (
    <section
      aria-label={`${presenterName}, your AI presenter`}
      className="relative grid min-h-0 flex-1 place-items-center overflow-hidden rounded-[2rem] bg-stage text-white"
    >
      <div className="absolute left-5 top-5">
        <StatusChip state={state} agentJoined={agentJoined} />
      </div>

      {video ? (
        <div className="size-full [&_video]:size-full [&_video]:object-cover">{video}</div>
      ) : (
        <VoiceRings
          state={agentJoined ? state : 'listening'}
          className={agentJoined ? 'w-[min(26rem,60%)]' : 'w-[min(26rem,60%)] opacity-50'}
        />
      )}

      <div className="absolute bottom-5 left-6">
        <p className="text-lg font-semibold leading-tight">{presenterName}</p>
        <p className="text-sm text-white/75">AI presenter</p>
      </div>

      <div className="absolute bottom-5 right-5 w-52">{selfTile}</div>
    </section>
  );
}
