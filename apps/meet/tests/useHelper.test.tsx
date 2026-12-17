import { envelope, type ArrowShowMessage } from '@showpath/protocol';
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { describeHelper } from '@/room/HelperStatus';

vi.mock('@/lib/config', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/config')>()),
  HELPER_EXTENSION_ID: 'abcdefghijklmnopabcdefghijklmnop',
  PRODUCT_DOMAIN: 'localhost:3000',
}));

const { useHelper } = await import('@/hooks/useHelper');

const MEETING_ID = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';

/** A fake chrome.runtime port, so no real extension is needed. */
class FakePort {
  sent: unknown[] = [];
  closed = false;
  private onMessage: Array<(m: unknown) => void> = [];
  private onDisconnect: Array<() => void> = [];
  postMessage = (m: unknown) => void this.sent.push(m);
  disconnect = () => {
    this.closed = true;
  };
  // What the extension would do:
  fromExtension(m: unknown) {
    this.onMessage.forEach((f) => f(m));
  }
  drop() {
    this.onDisconnect.forEach((f) => f());
  }
  api = {
    postMessage: this.postMessage,
    disconnect: this.disconnect,
    onMessage: { addListener: (f: (m: unknown) => void) => this.onMessage.push(f) },
    onDisconnect: { addListener: (f: () => void) => this.onDisconnect.push(f) },
  };
}

let ports: FakePort[];
const send = vi.fn(async () => true);

beforeEach(() => {
  vi.useFakeTimers();
  ports = [];
  send.mockClear();
  sessionStorage.clear();
  (window as unknown as { chrome: unknown }).chrome = {
    runtime: {
      connect: () => {
        const port = new FakePort();
        ports.push(port);
        return port.api;
      },
    },
  };
});
afterEach(() => {
  vi.useRealTimers();
  delete (window as unknown as { chrome?: unknown }).chrome;
});

const state = { active: true, permitted: true, product_tab_found: true };
const snapshot = {
  ...envelope(),
  type: 'page.snapshot' as const,
  url: 'https://a.com/',
  title: 't',
  headings: [],
  elements: [],
};
const arrow: ArrowShowMessage = {
  ...envelope(),
  type: 'arrow.show',
  step_id: 's1',
  label: 'Click here',
  mode: 'dom',
  target: { text: '+ New' },
};

describe('useHelper', () => {
  it('starts idle and does nothing until the customer presses Connect', () => {
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    expect(result.current.phase).toBe('idle');
    expect(ports).toHaveLength(0);
  });

  it('Connect opens a port, says hello with the meeting id and product domain, and shows the answer', async () => {
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    act(() => result.current.connect());
    expect(result.current.phase).toBe('connecting');
    expect(ports[0]!.sent[0]).toEqual({
      kind: 'hello',
      meeting_id: MEETING_ID,
      product_domain: 'localhost:3000',
    });

    act(() => ports[0]!.fromExtension({ kind: 'state', state }));
    expect(result.current.phase).toBe('connected');
    expect(result.current.state).toEqual(state);
    // The agent is told about the Helper.
    expect(send).toHaveBeenCalledWith(
      expect.objectContaining({
        type: 'helper.status',
        installed: true,
        permitted: true,
        product_tab_found: true,
      }),
    );
  });

  it('passes snapshots, clicks and page changes from the extension to the agent, and drops invalid ones', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    act(() => result.current.connect());
    act(() => ports[0]!.fromExtension({ kind: 'event', message: snapshot }));
    expect(send).toHaveBeenCalledWith(snapshot);

    send.mockClear();
    act(() =>
      ports[0]!.fromExtension({ kind: 'event', message: { ...snapshot, elements: 'nope' } }),
    );
    act(() => ports[0]!.fromExtension({ kind: 'run', code: 'alert(1)' }));
    expect(send).not.toHaveBeenCalled();
    warn.mockRestore();
  });

  it('forwards "dom" arrows to the extension but not "video" arrows', () => {
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    act(() => result.current.connect());
    act(() => result.current.sendArrow(arrow));
    act(() => result.current.sendArrow({ ...arrow, mode: 'video' }));
    const arrows = ports[0]!.sent.filter((m) => (m as { kind: string }).kind === 'arrow');
    expect(arrows).toHaveLength(1);
  });

  it('says "not installed" when nobody answers the port', () => {
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    act(() => result.current.connect());
    act(() => ports[0]!.drop());
    expect(result.current.phase).toBe('not_installed');
    expect(send).toHaveBeenCalledWith(
      expect.objectContaining({ type: 'helper.status', installed: false }),
    );
  });

  it('reconnects by itself when the extension drops a working port', () => {
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    act(() => result.current.connect());
    act(() => ports[0]!.fromExtension({ kind: 'state', state }));
    act(() => ports[0]!.drop());
    expect(result.current.phase).toBe('connecting');
    act(() => void vi.advanceTimersByTime(1100));
    expect(ports).toHaveLength(2);
    expect(ports[1]!.sent[0]).toMatchObject({ kind: 'hello' });
  });

  it('sends pings so the extension stays awake', () => {
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    act(() => result.current.connect());
    act(() => void vi.advanceTimersByTime(20_100));
    expect(ports[0]!.sent).toContainEqual({ kind: 'ping' });
  });

  it('tells the extension the meeting ended when the room closes', () => {
    const { result, unmount } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    act(() => result.current.connect());
    unmount();
    act(() => void vi.advanceTimersByTime(300));
    expect(ports[0]!.sent).toContainEqual({ kind: 'end' });
    expect(ports[0]!.closed).toBe(true);
  });

  it('after a refresh, reconnects without a click if the customer had pressed Connect', () => {
    sessionStorage.setItem('showpath.helper', MEETING_ID);
    const { result } = renderHook(() => useHelper({ meetingId: MEETING_ID, send }));
    expect(result.current.phase).toBe('connecting');
    expect(ports).toHaveLength(1);
  });
});

describe('describeHelper', () => {
  it('tells the customer the next step', () => {
    expect(describeHelper({ phase: 'idle', state: null }).text).toBe('Helper not connected');
    expect(describeHelper({ phase: 'not_installed', state: null }).hint).toMatch(/Install/);
    expect(
      describeHelper({ phase: 'connected', state: { ...state, permitted: false } }).hint,
    ).toMatch(/Allow/);
    expect(
      describeHelper({ phase: 'connected', state: { ...state, product_tab_found: false } }).hint,
    ).toMatch(/Open localhost:3000/);
    expect(describeHelper({ phase: 'connected', state })).toMatchObject({
      text: 'Helper ready',
      ready: true,
    });
  });
});
