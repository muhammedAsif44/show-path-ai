import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { RoomLayout, type RoomLayoutProps } from '@/room/RoomLayout';
import { ScreenShareView, VIDEO_ARROW_TIP } from '@/room/ScreenShareView';
import { TooltipProvider } from '@/components/ui/tooltip';
import { vi } from 'vitest';

// jsdom has no layout, so give every element a frame size and every video a picture size.
beforeEach(() => {
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, value: 800 });
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, value: 600 });
  Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', {
    configurable: true,
    value: 1920,
  });
  Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', {
    configurable: true,
    value: 1080,
  });
});
afterEach(() => {
  // @ts-expect-error remove the fake sizes again
  delete HTMLElement.prototype.clientWidth;
  // @ts-expect-error remove the fake sizes again
  delete HTMLElement.prototype.clientHeight;
  // @ts-expect-error remove the fake sizes again
  delete HTMLVideoElement.prototype.videoWidth;
  // @ts-expect-error remove the fake sizes again
  delete HTMLVideoElement.prototype.videoHeight;
});

describe('ScreenShareView', () => {
  it('shows the tip and draws the arrow over the real video position', async () => {
    render(
      <ScreenShareView
        video={<video data-testid="shared" />}
        arrow={{ box: [0.5, 0.5, 0.1, 0.05], label: 'Click here' }}
      />,
    );
    expect(screen.getByTestId('video-arrow-tip')).toHaveTextContent(VIDEO_ARROW_TIP);
    expect(VIDEO_ARROW_TIP).toBe(
      'Look here for arrows - or connect the Showpath Helper to see arrows on your real page.',
    );
    await waitFor(() => expect(screen.getByTestId('video-arrow-outline')).toBeInTheDocument());
    expect(Number.parseFloat(screen.getByTestId('video-arrow-outline').style.top)).toBeCloseTo(296);
  });

  it('shows the video without an arrow between steps', () => {
    render(<ScreenShareView video={<video />} arrow={null} />);
    expect(screen.queryByTestId('video-arrow')).toBeNull();
    expect(screen.getByTestId('video-arrow-tip')).toBeInTheDocument();
  });

  it('shows the Connect Helper button when given one', () => {
    render(
      <ScreenShareView video={<video />} arrow={null} action={<button>Connect Helper</button>} />,
    );
    expect(screen.getByRole('button', { name: 'Connect Helper' })).toBeInTheDocument();
  });
});

describe('RoomLayout with a guide view', () => {
  function layout(over: Partial<RoomLayoutProps>) {
    const props: RoomLayoutProps = {
      productName: 'Orvyn PMS',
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
      shareOn: true,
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
  }

  it("shows the shared screen instead of Maya's stage when a guide view is given", () => {
    layout({ guideView: <div data-testid="guide">shared screen</div> });
    expect(screen.getByTestId('guide')).toBeInTheDocument();
    expect(screen.queryByLabelText(/your AI presenter/)).toBeNull();
  });

  it("shows Maya's stage when there is no guide view", () => {
    layout({});
    expect(screen.getByLabelText(/your AI presenter/)).toBeInTheDocument();
  });
});
