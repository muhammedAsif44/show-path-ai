/**
 * useProtocol: send and receive Showpath protocol messages over the LiveKit data channel.
 *
 * Receive: every message from LiveKit goes through acceptAgentMessage(), which only lets
 *   through valid messages that really came from the AI agent. The rest is ignored with a console.warn.
 * Send: messages are checked with the same Zod schemas before they leave the browser.
 *
 * Must be used inside <LiveKitRoom>.
 */
import { useDataChannel } from '@livekit/components-react';
import {
  envelope,
  isClientToAgent,
  safeParseMessage,
  type AgentToClientMessage,
  type ClientToAgentMessage,
} from '@showpath/protocol';
import { useCallback, useEffect, useRef } from 'react';

import { PROTOCOL_TOPIC } from '@/lib/config';
import { acceptAgentMessage } from '@/lib/protocolFilter';

/** LiveKit reliable data packets can hold up to 15 KiB. Stay below it. */
const MAX_PACKET_BYTES = 15 * 1024;

const encoder = new TextEncoder();

export interface UseProtocol {
  /** Send any browser-to-agent message. Returns false if it was invalid or too big (nothing is sent). */
  send: (message: ClientToAgentMessage) => Promise<boolean>;
  /** Send a chat message. Returns the message that was sent, or null if the text was empty or invalid. */
  sendChat: (text: string) => Promise<ClientToAgentMessage | null>;
}

export function useProtocol(onAgentMessage: (message: AgentToClientMessage) => void): UseProtocol {
  // Keep the newest callback without re-subscribing to the data channel on every render.
  const callbackRef = useRef(onAgentMessage);
  useEffect(() => {
    callbackRef.current = onAgentMessage;
  }, [onAgentMessage]);

  const { send: sendPacket } = useDataChannel(PROTOCOL_TOPIC, (incoming) => {
    const message = acceptAgentMessage({
      payload: incoming.payload,
      topic: incoming.topic,
      fromAgent: incoming.from?.isAgent === true,
    });
    if (message) callbackRef.current(message);
  });

  const send = useCallback(
    async (message: ClientToAgentMessage): Promise<boolean> => {
      const checked = safeParseMessage(message);
      if (!checked.success || !isClientToAgent(checked.data)) {
        console.warn('[protocol] refused to send an invalid or wrong-direction message');
        return false;
      }
      const bytes = encoder.encode(JSON.stringify(checked.data));
      if (bytes.byteLength > MAX_PACKET_BYTES) {
        console.warn('[protocol] refused to send: message is bigger than 15 KiB');
        return false;
      }
      await sendPacket(bytes, { reliable: true, topic: PROTOCOL_TOPIC });
      return true;
    },
    [sendPacket],
  );

  const sendChat = useCallback(
    async (text: string): Promise<ClientToAgentMessage | null> => {
      const trimmed = text.trim();
      if (!trimmed) return null;
      const message: ClientToAgentMessage = { ...envelope(), type: 'chat', text: trimmed };
      return (await send(message)) ? message : null;
    },
    [send],
  );

  return { send, sendChat };
}
