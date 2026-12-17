/**
 * DEVELOPMENT ONLY: open http://localhost:5173/dev/room
 * Shows the meeting screen with pretend data, so you can see every state without LiveKit or an AI.
 * Not included in the production build.
 */
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import type { Quality } from '@/room/ConnectionBadge';
import type { MeetingState, PresenterState } from '@/room/meetingState';
import type { LinkState } from '@/room/ReconnectBanner';
import { RoomLayout } from '@/room/RoomLayout';

const STATES: PresenterState[] = ['listening', 'thinking', 'looking', 'speaking', 'waiting_click'];
const QUALITIES: Quality[] = ['excellent', 'good', 'poor', 'lost'];

const chat: MeetingState['chat'] = [
  {
    id: '1',
    from: 'maya',
    text: 'Hi Ravi, I will show you how to create an invoice in TecBooks.',
    ts: 1,
  },
  { id: '2', from: 'you', text: 'Where do I start?', ts: 2 },
  { id: '3', from: 'maya', text: 'Click Sales on the left.', ts: 3 },
];
const plan: MeetingState['plan'] = {
  planId: 'accountant-basics',
  items: [
    { id: 'a', title: 'Create a customer', state: 'done' },
    { id: 'b', title: 'Create an invoice', state: 'active' },
    { id: 'c', title: 'Record a payment', state: 'todo' },
  ],
};

export default function RoomPreview() {
  const [presenter, setPresenter] = useState<PresenterState>('speaking');
  const [agentJoined, setAgentJoined] = useState(true);
  const [link, setLink] = useState<LinkState>('ok');
  const [quality, setQuality] = useState<Quality>('good');
  const [micOn, setMicOn] = useState(true);
  const [camOn, setCamOn] = useState(false);
  const [shareOn, setShareOn] = useState(false);
  const [notice, setNotice] = useState(false);
  const [messages, setMessages] = useState(chat);
  const [helperPhase, setHelperPhase] = useState<
    'idle' | 'connecting' | 'connected' | 'not_installed'
  >('idle');
  const [helperPermitted, setHelperPermitted] = useState(false);

  return (
    <>
      <RoomLayout
        productName="TecBooks"
        customerName="Ravi Kumar"
        presenter={presenter}
        agentJoined={agentJoined}
        selfVideo={null}
        caption="Click Sales on the left, then choose New Invoice."
        chat={messages}
        plan={plan}
        handoff={null}
        link={link}
        quality={quality}
        micOn={micOn}
        camOn={camOn}
        shareOn={shareOn}
        notice={
          notice
            ? 'We could not use your microphone. Allow it in your browser, then turn it on again.'
            : null
        }
        onToggleMic={() => setMicOn((v) => !v)}
        onToggleCam={() => setCamOn((v) => !v)}
        onToggleShare={() => setShareOn((v) => !v)}
        onLeave={() => undefined}
        helper={{
          phase: helperPhase,
          state:
            helperPhase === 'connected'
              ? { active: true, permitted: helperPermitted, product_tab_found: helperPermitted }
              : null,
          connect: () => {
            setHelperPhase('connected');
            setHelperPermitted(false);
          },
        }}
        onSendChat={(text) => {
          setMessages((m) => [
            ...m,
            { id: String(m.length + 1), from: 'you', text, ts: Date.now() },
          ]);
          return Promise.resolve(true);
        }}
      />
      <div
        data-testid="preview-panel"
        aria-label="Preview controls (development only)"
        className="fixed left-1/2 top-1.5 z-50 flex max-w-[52rem] -translate-x-1/2 flex-nowrap gap-1.5 overflow-x-auto rounded-full border bg-card px-3 py-1.5 text-xs shadow-lg"
      >
        {STATES.map((s) => (
          <Button
            key={s}
            size="xs"
            variant={presenter === s ? 'default' : 'outline'}
            onClick={() => setPresenter(s)}
          >
            {s}
          </Button>
        ))}
        <Button size="xs" variant="outline" onClick={() => setHelperPermitted((v) => !v)}>
          helper {helperPermitted ? 'allowed' : 'not allowed'}
        </Button>
        <Button size="xs" variant="outline" onClick={() => setHelperPhase('not_installed')}>
          helper missing
        </Button>
        <Button size="xs" variant="outline" onClick={() => setAgentJoined((v) => !v)}>
          agent {agentJoined ? 'joined' : 'missing'}
        </Button>
        <Button
          size="xs"
          variant="outline"
          onClick={() => setLink((v) => (v === 'ok' ? 'reconnecting' : 'ok'))}
        >
          reconnecting
        </Button>
        <Button size="xs" variant="outline" onClick={() => setNotice((v) => !v)}>
          mic problem
        </Button>
        {QUALITIES.map((q) => (
          <Button
            key={q}
            size="xs"
            variant={quality === q ? 'default' : 'outline'}
            onClick={() => setQuality(q)}
          >
            {q}
          </Button>
        ))}
      </div>
    </>
  );
}
