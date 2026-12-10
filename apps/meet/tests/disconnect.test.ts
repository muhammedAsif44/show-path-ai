import { DisconnectReason } from 'livekit-client';
import { describe, expect, it } from 'vitest';

import { keepsPass, outcomeOf } from '@/lib/disconnect';

describe('outcomeOf', () => {
  it('knows when the customer pressed Leave', () => {
    expect(outcomeOf(DisconnectReason.CLIENT_INITIATED)).toBe('left');
  });

  it.each([
    DisconnectReason.ROOM_CLOSED,
    DisconnectReason.ROOM_DELETED,
    DisconnectReason.PARTICIPANT_REMOVED,
  ])('knows when the meeting was ended on the server (%s)', (reason) =>
    expect(outcomeOf(reason)).toBe('ended'),
  );

  it('knows when the same invite joined somewhere else', () => {
    expect(outcomeOf(DisconnectReason.DUPLICATE_IDENTITY)).toBe('elsewhere');
  });

  it.each([
    undefined,
    DisconnectReason.UNKNOWN_REASON,
    DisconnectReason.JOIN_FAILURE,
    DisconnectReason.SERVER_SHUTDOWN,
    DisconnectReason.CONNECTION_TIMEOUT,
  ])('treats anything else as a lost connection (%s)', (reason) =>
    expect(outcomeOf(reason)).toBe('lost'),
  );
});

describe('keepsPass', () => {
  it('keeps the pass only when rejoining makes sense', () => {
    expect(keepsPass('lost')).toBe(true);
    expect(keepsPass('elsewhere')).toBe(true);
    expect(keepsPass('left')).toBe(false);
    expect(keepsPass('ended')).toBe(false);
  });
});
