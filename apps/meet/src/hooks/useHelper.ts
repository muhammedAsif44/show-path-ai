/**
 * useHelper: connects the meeting to the Showpath Helper Chrome extension.
 *
 *   customer clicks "Connect Helper"
 *     -> we open a port to the extension and send { hello, meeting_id, product_domain }
 *     -> the extension asks the customer to allow that ONE site, then starts reading the product tab
 *     -> page.snapshot / page.changed / click go to the AI agent (LiveKit data channel)
 *     -> arrow.show / arrow.clear from the agent go to the extension (see sendArrow)
 *
 * The extension is only active during the meeting: when this hook unmounts we tell it to end.
 */
import {
  envelope,
  type ArrowClearMessage,
  type ArrowShowMessage,
  type ClientToAgentMessage,
  type HelperState,
  type HelperToMeet,
} from '@showpath/protocol';
import { useCallback, useEffect, useRef, useState } from 'react';

import { HELPER_EXTENSION_ID, PRODUCT_DOMAIN } from '@/lib/config';
import { browserSupportsHelper, openHelperPort, type HelperPort } from '@/lib/helperBridge';

/** Remember "the customer pressed Connect" for this tab, so a page refresh reconnects by itself. */
const STORAGE_KEY = 'showpath.helper';
const PING_MS = 20_000; // keeps the extension's background worker awake
const RETRY_MIN_MS = 1_000;
const RETRY_MAX_MS = 10_000;
const END_DELAY_MS = 200;

export type HelperPhase =
  | 'unavailable' // not set up (no extension id / product domain) or the browser cannot do it
  | 'not_installed' // we tried to connect and nothing answered
  | 'idle' // set up, the customer has not pressed Connect
  | 'connecting'
  | 'connected';

export interface UseHelper {
  phase: HelperPhase;
  /** What the extension reported (permission, product tab). Null until it answers. */
  state: HelperState | null;
  connect: () => void;
  /** Pass an arrow command from the agent on to the extension. */
  sendArrow: (message: ArrowShowMessage | ArrowClearMessage) => void;
}

interface Options {
  meetingId: string;
  /** Sends a protocol message to the AI agent. */
  send: (message: ClientToAgentMessage) => Promise<boolean>;
}

export function useHelper({ meetingId, send }: Options): UseHelper {
  const configured = HELPER_EXTENSION_ID !== '' && PRODUCT_DOMAIN !== '' && browserSupportsHelper();
  const [phase, setPhase] = useState<HelperPhase>(() =>
    !configured
      ? 'unavailable'
      : sessionStorage.getItem(STORAGE_KEY) === meetingId
        ? 'connecting'
        : 'idle',
  );
  const [state, setState] = useState<HelperState | null>(null);
  const [retry, setRetry] = useState(0);

  const portRef = useRef<HelperPort | null>(null);
  const sendRef = useRef(send);
  const wanted = useRef(false); // the customer wants the Helper on
  const retryTimer = useRef<number | undefined>(undefined);
  const endTimer = useRef<number | undefined>(undefined);
  const pingTimer = useRef<number | undefined>(undefined);
  const retryDelay = useRef(RETRY_MIN_MS);
  const gotAnswer = useRef(false);

  useEffect(() => {
    sendRef.current = send;
  }, [send]);

  const tellAgent = useCallback((installed: boolean, s: HelperState | null) => {
    void sendRef.current({
      ...envelope(),
      type: 'helper.status',
      installed,
      permitted: s?.permitted ?? false,
      product_tab_found: s?.product_tab_found ?? false,
    });
  }, []);

  const onMessage = useCallback(
    (message: HelperToMeet) => {
      if (message.kind === 'state') {
        gotAnswer.current = true;
        retryDelay.current = RETRY_MIN_MS;
        setPhase('connected');
        setState(message.state);
        tellAgent(true, message.state);
      } else {
        void sendRef.current(message.message);
      }
    },
    [tellAgent],
  );

  const open = useCallback(() => {
    window.clearTimeout(retryTimer.current);
    portRef.current?.close();
    gotAnswer.current = false;

    const port = openHelperPort(HELPER_EXTENSION_ID, onMessage, () => {
      window.clearInterval(pingTimer.current);
      portRef.current = null;
      if (!wanted.current) return;
      if (!gotAnswer.current) {
        // Nobody answered: the extension is not installed (or is disabled).
        setPhase('not_installed');
        setState(null);
        tellAgent(false, null);
        return;
      }
      // The extension's worker restarted or the browser dropped the port: reconnect quietly.
      setPhase('connecting');
      retryTimer.current = window.setTimeout(() => setRetry((n) => n + 1), retryDelay.current);
      retryDelay.current = Math.min(retryDelay.current * 2, RETRY_MAX_MS);
    });
    if (!port) {
      window.setTimeout(() => setPhase('not_installed'), 0);
      return;
    }
    portRef.current = port;
    port.send({ kind: 'hello', meeting_id: meetingId, product_domain: PRODUCT_DOMAIN });
    pingTimer.current = window.setInterval(() => port.send({ kind: 'ping' }), PING_MS);
  }, [meetingId, onMessage, tellAgent]);

  // Reconnecting: the timer above bumps a counter and this effect opens the port again.
  useEffect(() => {
    if (retry > 0 && wanted.current) open();
  }, [retry, open]);

  const connect = useCallback(() => {
    if (!configured) return;
    wanted.current = true;
    sessionStorage.setItem(STORAGE_KEY, meetingId);
    setPhase('connecting');
    open();
  }, [configured, meetingId, open]);

  // After a page refresh: reconnect if the customer had pressed Connect in this tab.
  // When the room closes (leaving, or the meeting ending): tell the extension to stop.
  // The stop is delayed a moment: React (in development) closes and reopens the room at once,
  // and that must not end the meeting.
  useEffect(() => {
    if (endTimer.current !== undefined) {
      window.clearTimeout(endTimer.current); // quick reopen: keep the same connection
      endTimer.current = undefined;
    } else if (configured && sessionStorage.getItem(STORAGE_KEY) === meetingId) {
      wanted.current = true;
      open();
    }
    return () => {
      window.clearTimeout(retryTimer.current);
      endTimer.current = window.setTimeout(() => {
        endTimer.current = undefined;
        window.clearInterval(pingTimer.current);
        if (wanted.current) portRef.current?.send({ kind: 'end' });
        wanted.current = false;
        portRef.current?.close();
        portRef.current = null;
      }, END_DELAY_MS);
    };
  }, [configured, meetingId, open]);

  const sendArrow = useCallback((message: ArrowShowMessage | ArrowClearMessage) => {
    if (message.type === 'arrow.show' && message.mode !== 'dom') return; // "video" arrows are drawn elsewhere
    portRef.current?.send({ kind: 'arrow', message });
  }, []);

  return { phase, state, connect, sendArrow };
}
