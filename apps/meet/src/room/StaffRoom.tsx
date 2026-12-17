/**
 * The meeting screen for a team member who joined from the admin panel ("Live meetings" > Join).
 * Must be rendered inside <LiveKitRoom>.
 *
 * Same LiveKit room as the customer and the AI. The team member sees the customer's shared
 * screen, hears everyone (RoomAudioRenderer in the page), reads the captions of all three, and
 * can press "Let Maya continue" to hand the meeting back. They never share their own screen.
 */
import {
  isTrackReference,
  useRoomContext,
  useTrackToggle,
  useTracks,
  VideoTrack,
} from '@livekit/components-react';
import { envelope } from '@showpath/protocol';
import { Track } from 'livekit-client';
import { useEffect, useReducer, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { useProtocol } from '@/hooks/useProtocol';
import { usePresenterName } from '@/lib/presenter';
import { cn } from '@/lib/utils';
import { initialMeetingState, meetingReducer, type ChatItem } from '@/room/meetingState';

interface Props {
  customerName: string;
}

export function StaffRoom({ customerName }: Props) {
  const [state, dispatch] = useReducer(meetingReducer, initialMeetingState);
  const { send } = useProtocol((message) => dispatch({ kind: 'agent_message', message }));
  const room = useRoomContext();
  const presenterName = usePresenterName();
  const mic = useTrackToggle({ source: Track.Source.Microphone });
  const [handBackFailed, setHandBackFailed] = useState(false);

  const screens = useTracks([Track.Source.ScreenShare]);
  const customerScreen = screens.find((t) => isTrackReference(t) && !t.participant.isLocal);

  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => endRef.current?.scrollIntoView?.({ block: 'end' }), [state.chat.length]);

  const youAreOn = state.handoff?.state === 'joined';
  const handBack = async () => {
    const sent = await send({ ...envelope(), type: 'staff.release' });
    setHandBackFailed(!sent);
  };

  const who = (item: ChatItem) =>
    item.from === 'maya'
      ? presenterName
      : item.from === 'staff'
        ? (item.name ?? 'Team')
        : customerName;

  return (
    <main className="grid min-h-dvh grid-rows-[auto_1fr] bg-background lg:h-dvh">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b bg-card px-5 py-3">
        <div>
          <h1 className="text-lg font-semibold">Meeting with {customerName}</h1>
          <p role="status" className="text-sm text-muted-foreground">
            {youAreOn
              ? `You are talking. ${presenterName} is quiet and keeps the captions.`
              : `${presenterName} is answering. Say "${presenterName}, please continue" to hand back any time.`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant={mic.enabled ? 'secondary' : 'default'}
            onClick={() => void mic.toggle()}
            disabled={mic.pending}
            aria-pressed={!mic.enabled}
          >
            {mic.enabled ? 'Mute' : 'Unmute'}
          </Button>
          <Button onClick={() => void handBack()} disabled={!youAreOn}>
            Let {presenterName} continue
          </Button>
          <Button variant="outline" onClick={() => void room.disconnect()}>
            Leave
          </Button>
        </div>
      </header>

      <div className="grid min-h-0 gap-4 p-4 lg:grid-cols-[1fr_380px]">
        <section
          aria-label="Customer's screen"
          className="grid min-h-64 place-items-center rounded-xl bg-ink/95"
        >
          {customerScreen && isTrackReference(customerScreen) ? (
            <VideoTrack trackRef={customerScreen} className="max-h-full w-full object-contain" />
          ) : (
            <p className="px-6 text-center text-white">The customer is not sharing their screen.</p>
          )}
        </section>

        <section aria-label="Captions" className="flex min-h-0 flex-col rounded-xl border bg-card">
          <h2 className="border-b px-5 py-3 font-semibold">Captions</h2>
          <div aria-live="polite" className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-4">
            {state.chat.length === 0 ? (
              <p className="text-muted-foreground">What everyone says appears here.</p>
            ) : (
              state.chat.map((item) => (
                <div
                  key={item.id}
                  className={cn(
                    'border-l-4 pl-3',
                    item.from === 'maya'
                      ? 'border-primary'
                      : item.from === 'staff'
                        ? 'border-mint'
                        : 'border-border',
                  )}
                >
                  <p className="text-sm font-semibold">{who(item)}</p>
                  <p className="whitespace-pre-wrap break-words">{item.text}</p>
                </div>
              ))
            )}
            <div ref={endRef} />
          </div>
          {handBackFailed && (
            <p role="alert" className="border-t px-5 py-3 text-sm text-destructive">
              The hand-back was not sent. Say "{presenterName}, please continue" instead.
            </p>
          )}
        </section>
      </div>
    </main>
  );
}
