import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { useCtx } from '@/components/Layout';
import { Button, Empty, ErrorText, Loaded, Panel, Title } from '@/components/ui';
import { api } from '@/lib/api';
import { LANGUAGES, type Handoff, type LiveMeeting } from '@/lib/types';

const REFRESH_MS = 5000;

function since(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  return minutes < 1 ? 'just now' : `${minutes} min ago`;
}

function HandoffBox({ handoff }: { handoff: Handoff }) {
  const label =
    handoff.status === 'requested'
      ? 'Needs a person'
      : handoff.status === 'joined'
        ? `${handoff.staff_name ?? 'A teammate'} joined`
        : 'Handoff ended';
  return (
    <div className="mt-3 rounded-lg bg-canvas p-3 text-sm">
      <p>
        <span
          className={`mr-2 inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${
            handoff.status === 'requested' ? 'bg-coral text-ink' : 'bg-mint text-ink'
          }`}
        >
          {label}
        </span>
        {handoff.reason_text}
      </p>
      {handoff.summary && (
        <p className="mt-2">
          <span className="font-medium">Summary: </span>
          {handoff.summary}
        </p>
      )}
      {handoff.last_question && (
        <p className="mt-1">
          <span className="font-medium">Last question: </span>
          {handoff.last_question}
        </p>
      )}
      {handoff.page_key && (
        <p className="mt-1">
          <span className="font-medium">Page: </span>
          {handoff.page_key}
        </p>
      )}
      {handoff.alert_error && (
        <p className="mt-1 text-[#b83a1c]">Alert problem: {handoff.alert_error}</p>
      )}
    </div>
  );
}

/** Meetings happening now. "Join" opens the meeting app in a new tab, in the SAME room. */
export function Live() {
  const { productId } = useCtx();
  const query = useQuery({
    queryKey: ['live', productId],
    queryFn: () => api<LiveMeeting[]>(`/products/${productId}/live`),
    refetchInterval: REFRESH_MS,
  });
  const [joining, setJoining] = useState<string | null>(null);
  const join = useMutation({
    mutationFn: (meetingId: string) =>
      api<{ join_url: string }>(`/products/${productId}/meetings/${meetingId}/join`, 'POST'),
  });

  const onJoin = (meetingId: string) => {
    // Open the tab now (inside the click), or the browser blocks it as a pop-up.
    const tab = window.open('', '_blank');
    setJoining(meetingId);
    join.mutate(meetingId, {
      onSuccess: ({ join_url }) => {
        if (tab) {
          tab.opener = null;
          tab.location.href = join_url;
        } else {
          window.location.href = join_url;
        }
      },
      onError: () => tab?.close(),
      onSettled: () => setJoining(null),
    });
  };

  return (
    <>
      <Title
        text="Live meetings"
        description="Meetings happening now. Join when a customer asks for a person."
      >
        <p className="text-sm text-ink/70">Updates every 5 seconds.</p>
      </Title>
      <ErrorText error={join.error} />
      <Loaded query={query}>
        {(meetings) =>
          meetings.length === 0 ? (
            <Empty
              title="No live meetings right now"
              hint="A meeting shows here while a customer is talking to the AI."
            />
          ) : (
            meetings.map((m) => (
              <Panel key={m.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="font-semibold">{m.customer_name}</h2>
                    <p className="text-sm text-ink/70">
                      Started {since(m.created_at)} ·{' '}
                      {LANGUAGES[m.language as keyof typeof LANGUAGES] ?? m.language} ·{' '}
                      {m.role ?? 'no role'}
                    </p>
                  </div>
                  <Button
                    onClick={() => onJoin(m.id)}
                    disabled={joining === m.id}
                    aria-label={`Join the meeting with ${m.customer_name}`}
                  >
                    {joining === m.id ? 'Opening…' : 'Join'}
                  </Button>
                </div>
                {m.handoff && <HandoffBox handoff={m.handoff} />}
              </Panel>
            ))
          )
        }
      </Loaded>
    </>
  );
}
