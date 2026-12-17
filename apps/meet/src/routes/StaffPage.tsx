import { LiveKitRoom, RoomAudioRenderer } from '@livekit/components-react';
import { useEffect, useState } from 'react';

import { PRESENTER_NAME } from '@/lib/config';
import { PresenterContext } from '@/lib/presenter';
import { readStaffPass } from '@/lib/staffPass';
import { StaffRoom } from '@/room/StaffRoom';

function Message({ title, body }: { title: string; body: string }) {
  return (
    <main className="mx-auto grid min-h-dvh max-w-md place-items-center px-6 text-center">
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="text-muted-foreground">{body}</p>
      </div>
    </main>
  );
}

/** /staff#token=...: a team member joins a customer's meeting (opened by the admin panel). */
export function StaffPage() {
  // Read the pass once, then remove it from the address bar and history.
  const [pass] = useState(() => readStaffPass(window.location.hash));
  const [left, setLeft] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    if (window.location.hash) {
      window.history.replaceState(null, '', window.location.pathname);
    }
  }, []);

  if (!pass) {
    return (
      <Message
        title="Open Join again"
        body="This page only opens from the Join button on the admin panel's Live meetings page."
      />
    );
  }
  if (left) {
    return (
      <Message
        title="You left the meeting"
        body="The AI presenter carries on with the customer. You can close this tab."
      />
    );
  }

  return (
    <LiveKitRoom
      serverUrl={pass.url}
      token={pass.token}
      connect
      audio
      video={false}
      onDisconnected={() => setLeft(true)}
      onMediaDeviceFailure={() =>
        setProblem('We could not use your microphone. Allow it in your browser, then unmute.')
      }
      className="contents"
    >
      <PresenterContext.Provider value={PRESENTER_NAME}>
        {problem && (
          <p role="alert" className="bg-coral px-5 py-2 text-ink">
            {problem}
          </p>
        )}
        <StaffRoom customerName={pass.name || 'the customer'} />
      </PresenterContext.Provider>
      <RoomAudioRenderer />
    </LiveKitRoom>
  );
}
