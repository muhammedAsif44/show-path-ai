import { envelope, type AgentToClientMessage } from '@showpath/protocol';
import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { PROTOCOL_TOPIC } from '@/lib/config';

// Replace LiveKit's data channel with a fake, so no real room is needed.
type Incoming = { payload: Uint8Array; topic?: string; from?: { isAgent: boolean } };
let deliver: (message: Incoming) => void = () => undefined;
const sendPacket = vi.fn(async () => undefined);

vi.mock('@livekit/components-react', () => ({
  useDataChannel: (_topic: string, onMessage: (m: Incoming) => void) => {
    deliver = onMessage;
    return { send: sendPacket, isSending: false, message: undefined };
  },
}));

const { useProtocol } = await import('@/hooks/useProtocol');

const encode = (value: unknown) => new TextEncoder().encode(JSON.stringify(value));
const status: AgentToClientMessage = { ...envelope(), type: 'status', state: 'speaking' };
const fromAgent = { isAgent: true };

describe('useProtocol: receiving', () => {
  let received: AgentToClientMessage[];
  let warn: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    received = [];
    sendPacket.mockClear();
    warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    renderHook(() => useProtocol((m) => received.push(m)));
  });
  afterEach(() => warn.mockRestore());

  it('passes on a valid message from the agent', () => {
    deliver({ payload: encode(status), topic: PROTOCOL_TOPIC, from: fromAgent });
    expect(received).toEqual([status]);
    expect(warn).not.toHaveBeenCalled();
  });

  it('ignores and warns about an invalid message', () => {
    deliver({
      payload: encode({ ...status, state: 'sleeping' }),
      topic: PROTOCOL_TOPIC,
      from: fromAgent,
    });
    expect(received).toEqual([]);
    expect(warn).toHaveBeenCalledOnce();
  });

  it('ignores and warns about text that is not JSON', () => {
    deliver({
      payload: new TextEncoder().encode('not json'),
      topic: PROTOCOL_TOPIC,
      from: fromAgent,
    });
    expect(received).toEqual([]);
    expect(warn).toHaveBeenCalledOnce();
  });

  it('ignores a valid message from someone who is not the agent', () => {
    deliver({ payload: encode(status), topic: PROTOCOL_TOPIC, from: { isAgent: false } });
    deliver({ payload: encode(status), topic: PROTOCOL_TOPIC });
    expect(received).toEqual([]);
    expect(warn).toHaveBeenCalledTimes(2);
  });

  it('ignores a message that only the browser may send', () => {
    deliver({
      payload: encode({ ...envelope(), type: 'chat', text: 'I am pretending to be the agent' }),
      topic: PROTOCOL_TOPIC,
      from: fromAgent,
    });
    expect(received).toEqual([]);
    expect(warn).toHaveBeenCalledOnce();
  });

  it('ignores other topics without noise', () => {
    deliver({ payload: encode(status), topic: 'something-else', from: fromAgent });
    expect(received).toEqual([]);
    expect(warn).not.toHaveBeenCalled();
  });
});

describe('useProtocol: sending', () => {
  beforeEach(() => sendPacket.mockClear());

  it('sends chat as a checked protocol message on our topic', async () => {
    const { result } = renderHook(() => useProtocol(() => undefined));
    const sent = await result.current.sendChat('  How do I create an invoice?  ');
    expect(sent).toMatchObject({ type: 'chat', text: 'How do I create an invoice?', v: 1 });

    expect(sendPacket).toHaveBeenCalledOnce();
    const [bytes, options] = sendPacket.mock.calls[0] as unknown as [Uint8Array, object];
    expect(options).toEqual({ reliable: true, topic: PROTOCOL_TOPIC });
    expect(JSON.parse(new TextDecoder().decode(bytes))).toMatchObject({ type: 'chat' });
  });

  it('does not send empty chat', async () => {
    const { result } = renderHook(() => useProtocol(() => undefined));
    expect(await result.current.sendChat('   ')).toBeNull();
    expect(sendPacket).not.toHaveBeenCalled();
  });

  it('does not send chat that is too long for the protocol', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const { result } = renderHook(() => useProtocol(() => undefined));
    expect(await result.current.sendChat('x'.repeat(2001))).toBeNull();
    expect(sendPacket).not.toHaveBeenCalled();
    warn.mockRestore();
  });
});
