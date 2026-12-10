/**
 * Decides whether a raw data-channel message from LiveKit may be used.
 * Pure function (no LiveKit inside), so it is easy to test.
 *
 * A message is accepted only if ALL are true:
 *  1. it came from the AI agent (anyone else in the room could try to fake an arrow),
 *  2. it is on our topic,
 *  3. it is valid JSON that passes the Zod schema from packages/protocol,
 *  4. it is a message the agent is allowed to send to the browser.
 * Anything else is ignored with a console.warn.
 */
import { isAgentToClient, safeParseMessage, type AgentToClientMessage } from '@showpath/protocol';

import { PROTOCOL_TOPIC } from '@/lib/config';

export interface RawIncoming {
  payload: Uint8Array;
  topic?: string | undefined;
  /** True only if LiveKit says the sender is an AI agent. */
  fromAgent: boolean;
}

const decoder = new TextDecoder();

export function acceptAgentMessage(incoming: RawIncoming): AgentToClientMessage | null {
  if (incoming.topic !== PROTOCOL_TOPIC) return null; // not ours, not worth a warning

  if (!incoming.fromAgent) {
    console.warn('[protocol] ignored a message that did not come from the agent');
    return null;
  }

  let json: unknown;
  try {
    json = JSON.parse(decoder.decode(incoming.payload));
  } catch {
    console.warn('[protocol] ignored a message that is not valid JSON');
    return null;
  }

  const result = safeParseMessage(json);
  if (!result.success) {
    console.warn('[protocol] ignored an invalid message', result.error.issues[0]?.message);
    return null;
  }
  if (!isAgentToClient(result.data)) {
    console.warn('[protocol] ignored a message type the agent may not send:', result.data.type);
    return null;
  }
  return result.data;
}
