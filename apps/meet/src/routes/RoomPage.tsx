import { LiveKitRoom, RoomAudioRenderer } from '@livekit/components-react';
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';

import { keepsPass, outcomeOf, type Outcome } from '@/lib/disconnect';
import { PRESENTER_NAME } from '@/lib/config';
import { PresenterContext } from '@/lib/presenter';
import { clearMeeting, loadMeeting } from '@/lib/session';
import { LiveRoom } from '@/room/LiveRoom';

/** /m/:meetingId: the meeting room. The LiveKit pass comes from this tab's sessionStorage. */
export function RoomPage() {
  const { meetingId = '' } = useParams();
  const navigate = useNavigate();
  const [stored] = useState(() => loadMeeting(meetingId));
  const [notice, setNotice] = useState<string | null>(null);

  if (!stored) {
    return (
      <main className="mx-auto grid min-h-dvh max-w-md place-items-center px-6 text-center">
        <div className="space-y-4">
          <h1 className="text-2xl font-semibold">Open your invite link again</h1>
          <p className="text-muted-foreground">
            We can only open a meeting from the invite link in your email. Click that link to join.
          </p>
        </div>
      </main>
    );
  }

  /** Go to the "left" page. The pass is kept only when the customer might want to rejoin. */
  const finish = (outcome: Outcome) => {
    if (!keepsPass(outcome)) clearMeeting();
    void navigate('/left', { replace: true, state: { outcome, meetingId } });
  };

  return (
    <LiveKitRoom
      serverUrl={stored.livekitUrl}
      token={stored.token}
      connect
      audio
      video={false}
      onDisconnected={(reason) => finish(outcomeOf(reason))}
      onMediaDeviceFailure={(_failure, kind) =>
        setNotice(
          kind === 'audioinput'
            ? 'We could not use your microphone. Allow it in your browser, then turn it on again.'
            : 'We could not use your camera. Allow it in your browser, then turn it on again.',
        )
      }
      onError={() =>
        setNotice('Something went wrong with the connection. Please wait or try again.')
      }
      className="contents"
    >
      <PresenterContext.Provider value={stored.presenterName ?? PRESENTER_NAME}>
        <LiveRoom
          meetingId={stored.meetingId}
          productName={stored.productName}
          customerName={stored.customerName}
          notice={
            notice ??
            (stored.mode === 'teach'
              ? 'Teach session: what you say, your clicks and page screenshots are being saved.'
              : null)
          }
          onLeave={() => finish('left')}
        />
      </PresenterContext.Provider>
      <RoomAudioRenderer />
    </LiveKitRoom>
  );
}
