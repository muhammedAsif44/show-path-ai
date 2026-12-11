import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { TooltipProvider } from '@/components/ui/tooltip';
import { RoomLayout, type RoomLayoutProps } from '@/room/RoomLayout';

function setup(over: Partial<RoomLayoutProps> = {}) {
  const props: RoomLayoutProps = {
    productName: 'TecBooks',
    customerName: 'Ravi Kumar',
    presenter: 'listening',
    agentJoined: true,
    selfVideo: null,
    caption: null,
    chat: [],
    plan: null,
    handoff: null,
    link: 'ok',
    quality: 'good',
    micOn: true,
    camOn: false,
    shareOn: false,
    notice: null,
    onToggleMic: vi.fn(),
    onToggleCam: vi.fn(),
    onToggleShare: vi.fn(),
    onLeave: vi.fn(),
    onSendChat: vi.fn(async () => true),
    ...over,
  };
  render(
    <TooltipProvider>
      <RoomLayout {...props} />
    </TooltipProvider>,
  );
  return props;
}

describe('status chip', () => {
  it.each([
    ['listening', 'Listening'],
    ['thinking', 'Thinking'],
    ['looking', 'Looking at your screen'],
    ['speaking', 'Speaking'],
    ['waiting_click', 'Waiting for your click'],
  ] as const)('shows "%s" as "%s"', (presenter, text) => {
    setup({ presenter });
    expect(screen.getByTestId('status-chip')).toHaveTextContent(text);
  });

  it('says Maya is joining until the agent is in the room', () => {
    setup({ agentJoined: false, presenter: 'speaking' });
    expect(screen.getByTestId('status-chip')).toHaveTextContent('Maya is joining');
  });
});

describe('connection', () => {
  it('shows a banner while reconnecting, and none when fine', () => {
    setup({ link: 'reconnecting' });
    expect(screen.getByTestId('reconnect-banner')).toHaveTextContent('Reconnecting');
  });

  it('shows no banner when connected', () => {
    setup({ link: 'ok' });
    expect(screen.queryByTestId('reconnect-banner')).not.toBeInTheDocument();
  });

  it('shows connection quality in words, not only colour', () => {
    setup({ quality: 'poor' });
    expect(screen.getByTestId('connection-quality')).toHaveTextContent('Connection is weak');
  });
});

describe('captions', () => {
  it('shows what Maya is saying', () => {
    setup({ caption: 'Click Sales on the left.' });
    expect(screen.getByTestId('captions')).toHaveTextContent('Maya: Click Sales on the left.');
  });

  it('explains the empty area', () => {
    setup();
    expect(screen.getByTestId('captions')).toHaveTextContent('Captions appear here');
  });
});

describe('controls', () => {
  it('toggles the microphone and camera, and says on or off', async () => {
    const props = setup({ micOn: true, camOn: false });
    const user = userEvent.setup();
    const mic = screen.getByRole('button', { name: 'Microphone on' });
    const cam = screen.getByRole('button', { name: 'Camera off' });
    expect(mic).toHaveAttribute('aria-pressed', 'true');
    expect(cam).toHaveAttribute('aria-pressed', 'false');
    await user.click(mic);
    await user.click(cam);
    expect(props.onToggleMic).toHaveBeenCalledOnce();
    expect(props.onToggleCam).toHaveBeenCalledOnce();
  });

  it('leaves', async () => {
    const props = setup();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Leave' }));
    expect(props.onLeave).toHaveBeenCalledOnce();
  });

  it('starts screen sharing', async () => {
    const props = setup();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Share screen' }));
    expect(props.onToggleShare).toHaveBeenCalledOnce();
  });

  it('shows Stop sharing while sharing', () => {
    setup({ shareOn: true });
    expect(screen.getByRole('button', { name: 'Stop sharing' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('shows a friendly message and Share again when sharing stopped', async () => {
    const props = setup({ shareNotice: 'Screen sharing stopped.' });
    expect(screen.getByTestId('share-notice')).toHaveTextContent('Screen sharing stopped.');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Share again' }));
    expect(props.onToggleShare).toHaveBeenCalledOnce();
  });
});

describe('side panel', () => {
  it('has Chat and Plan tabs, Chat first', () => {
    setup();
    expect(screen.getByRole('tab', { name: /Chat/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: /Plan/ })).toHaveAttribute('aria-selected', 'false');
  });

  it('shows an invitation to chat when there are no messages', () => {
    setup();
    expect(screen.getByText(/Ask Maya anything here/)).toBeInTheDocument();
  });

  it('sends a chat message and clears the box', async () => {
    const props = setup();
    const user = userEvent.setup();
    const box = screen.getByLabelText('Message');
    await user.type(box, 'How do I create an invoice?');
    await user.click(screen.getByRole('button', { name: 'Send message' }));
    expect(props.onSendChat).toHaveBeenCalledWith('How do I create an invoice?');
    expect(box).toHaveValue('');
  });

  it('does not allow sending an empty message', () => {
    setup();
    expect(screen.getByRole('button', { name: 'Send message' })).toBeDisabled();
  });

  it('keeps the text and explains when sending fails', async () => {
    setup({ onSendChat: vi.fn(async () => false) });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Message'), 'Hello');
    await user.click(screen.getByRole('button', { name: 'Send message' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('not sent');
    expect(screen.getByLabelText('Message')).toHaveValue('Hello');
  });

  it('shows chat messages with who said them', () => {
    setup({
      chat: [
        { id: '1', from: 'maya', text: 'Hi Ravi', ts: 1 },
        { id: '2', from: 'you', text: 'Hello', ts: 2 },
      ],
    });
    const log = screen.getByRole('log', { name: 'Chat messages' });
    expect(log).toHaveTextContent('MayaHi Ravi');
    expect(log).toHaveTextContent('YouHello');
  });

  it('shows an empty Plan tab, and the plan when there is one', async () => {
    const user = userEvent.setup();
    setup();
    await user.click(screen.getByRole('tab', { name: /Plan/ }));
    expect(screen.getByText(/learning plan will appear here/)).toBeInTheDocument();
  });

  it('lists plan items with their state in words', async () => {
    setup({
      plan: {
        planId: 'p',
        items: [
          { id: 'a', title: 'Create a customer', state: 'done' },
          { id: 'b', title: 'Create an invoice', state: 'active' },
        ],
      },
    });
    await userEvent.setup().click(screen.getByRole('tab', { name: /Plan/ }));
    expect(screen.getByText('Create a customer')).toBeInTheDocument();
    expect(screen.getByText('(Done)')).toBeInTheDocument();
    expect(screen.getByText('(Now)')).toBeInTheDocument();
  });
});

describe('messages to the customer', () => {
  it('shows a problem notice as an alert', () => {
    setup({ notice: 'We could not use your microphone.' });
    expect(screen.getByRole('alert')).toHaveTextContent('could not use your microphone');
  });

  it('tells the customer when a teammate joins', () => {
    setup({ handoff: { state: 'joined', staffName: 'Priya' } });
    expect(screen.getByText('Priya has joined the meeting.')).toBeInTheDocument();
  });
});
