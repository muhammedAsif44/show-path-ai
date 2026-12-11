/**
 * The real meeting screen: reads the LiveKit room with hooks and gives the data to RoomLayout.
 * Must be rendered inside <LiveKitRoom>.
 *
 * LiveKit words, simply:
 *   room        = the call (ours is "meeting-<id>")
 *   participant = anyone in the call: the customer, Maya (the agent), later a support person
 *   track       = one stream a participant sends: microphone, camera, (later) screen share
 */
import {
  isTrackReference,
  useConnectionQualityIndicator,
  useConnectionState,
  useLocalParticipant,
  useRemoteParticipants,
  useSpeakingParticipants,
  useTrackToggle,
  useTracks,
  VideoTrack,
} from '@livekit/components-react';
import { ConnectionState, Track } from 'livekit-client';
import { useCallback, useEffect, useReducer } from 'react';

import { useProtocol } from '@/hooks/useProtocol';
import { SHARE_NOTICE_TEXT, useShareNotice } from '@/hooks/useShareNotice';
import { initialMeetingState, meetingReducer } from '@/room/meetingState';
import { RoomLayout } from '@/room/RoomLayout';
import type { LinkState } from '@/room/ReconnectBanner';

interface Props {
  productName: string;
  customerName: string;
  notice: string | null;
  onLeave: () => void;
}

export function LiveRoom({ productName, customerName, notice, onLeave }: Props) {
  const [state, dispatch] = useReducer(meetingReducer, initialMeetingState);
  const { sendChat } = useProtocol((message) => dispatch({ kind: 'agent_message', message }));

  const agent = useRemoteParticipants().find((p) => p.isAgent);
  // (useIsSpeaking would crash before the agent has joined, so look at everyone who is speaking.)
  const agentIsSpeaking = useSpeakingParticipants().some((p) => p.isAgent);
  const { localParticipant } = useLocalParticipant();
  const { quality } = useConnectionQualityIndicator({ participant: localParticipant });
  const connection = useConnectionState();

  const cameraTracks = useTracks([Track.Source.Camera]);
  const agentCamera = cameraTracks.find((t) => isTrackReference(t) && t.participant.isAgent);
  const myCamera = cameraTracks.find((t) => isTrackReference(t) && t.participant.isLocal);

  const mic = useTrackToggle({ source: Track.Source.Microphone });
  const cam = useTrackToggle({ source: Track.Source.Camera });
  // Ask the browser to offer a tab (not the whole screen): the agent only needs the product tab.
  const shareNotice = useShareNotice();
  const share = useTrackToggle({
    source: Track.Source.ScreenShare,
    captureOptions: { video: { displaySurface: 'browser' }, selfBrowserSurface: 'exclude' },
    onDeviceError: shareNotice.markDenied,
  });
  const { sync: syncShare } = shareNotice;
  useEffect(() => syncShare(share.enabled), [share.enabled, syncShare]);
  const onToggleShare = () => {
    if (share.enabled) shareNotice.markUserStop();
    void share.toggle();
  };

  const link: LinkState =
    connection === ConnectionState.Reconnecting || connection === ConnectionState.SignalReconnecting
      ? 'reconnecting'
      : connection === ConnectionState.Connecting
        ? 'connecting'
        : 'ok';

  // If the agent is audibly talking but no "status" message said so, still show it as speaking.
  const presenter =
    state.presenter === 'listening' && agentIsSpeaking ? 'speaking' : state.presenter;

  const onSendChat = useCallback(
    async (text: string) => {
      const sent = await sendChat(text);
      if (!sent || sent.type !== 'chat') return false;
      dispatch({ kind: 'you_sent_chat', id: sent.id, text: sent.text, ts: sent.ts });
      return true;
    },
    [sendChat],
  );

  const agentVideo =
    agentCamera && isTrackReference(agentCamera) ? (
      <VideoTrack trackRef={agentCamera} />
    ) : undefined;
  const selfVideo =
    myCamera && isTrackReference(myCamera) && cam.enabled ? (
      <VideoTrack trackRef={myCamera} />
    ) : null;

  return (
    <RoomLayout
      productName={productName}
      customerName={customerName}
      presenter={presenter}
      agentJoined={agent !== undefined}
      agentVideo={agentVideo}
      selfVideo={selfVideo}
      caption={state.liveCaption ?? lastMayaLine(state.chat)}
      chat={state.chat}
      plan={state.plan}
      handoff={state.handoff}
      link={link}
      quality={quality}
      micOn={mic.enabled}
      camOn={cam.enabled}
      micPending={mic.pending}
      camPending={cam.pending}
      shareOn={share.enabled}
      sharePending={share.pending}
      shareNotice={shareNotice.notice ? SHARE_NOTICE_TEXT[shareNotice.notice] : null}
      onToggleShare={onToggleShare}
      notice={notice}
      onToggleMic={() => void mic.toggle()}
      onToggleCam={() => void cam.toggle()}
      onLeave={onLeave}
      onSendChat={onSendChat}
    />
  );
}

/** The last thing Maya said, so the caption area is not empty between sentences. */
function lastMayaLine(chat: { from: 'you' | 'maya'; text: string }[]): string | null {
  for (let i = chat.length - 1; i >= 0; i -= 1) {
    const item = chat[i];
    if (item?.from === 'maya') return item.text;
  }
  return null;
}
