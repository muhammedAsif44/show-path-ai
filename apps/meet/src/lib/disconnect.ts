/** Turns LiveKit's "why did we disconnect" code into one of four things the customer can understand. */
import { DisconnectReason } from 'livekit-client';

export type Outcome =
  | 'left' // the customer pressed Leave
  | 'ended' // the meeting was closed on the server side
  | 'elsewhere' // the same invite joined from another tab or device
  | 'lost'; // everything else: network problems, server restarts, failed connection

export function outcomeOf(reason: DisconnectReason | undefined): Outcome {
  switch (reason) {
    case DisconnectReason.CLIENT_INITIATED:
      return 'left';
    case DisconnectReason.ROOM_CLOSED:
    case DisconnectReason.ROOM_DELETED:
    case DisconnectReason.PARTICIPANT_REMOVED:
      return 'ended';
    case DisconnectReason.DUPLICATE_IDENTITY:
      return 'elsewhere';
    default:
      return 'lost';
  }
}

/** After "left" and "ended" the pass is thrown away. After the other two it is kept, so Rejoin works. */
export function keepsPass(outcome: Outcome): boolean {
  return outcome === 'lost' || outcome === 'elsewhere';
}
