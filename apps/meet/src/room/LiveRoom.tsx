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
import { envelope, type ArrowClearMessage, type ArrowShowMessage } from '@showpath/protocol';
import { useCallback, useEffect, useReducer, useRef, useState } from 'react';

import { useHelper } from '@/hooks/useHelper';
import { useProtocol } from '@/hooks/useProtocol';
import { SHARE_NOTICE_TEXT, useShareNotice } from '@/hooks/useShareNotice';
import { initialMeetingState, meetingReducer } from '@/room/meetingState';
import { ScreenShareView } from '@/room/ScreenShareView';
import { StatusChip } from '@/room/StatusChip';
import { Button } from '@/components/ui/button';
import { RatingCard } from '@/room/RatingCard';
import { RoomLayout } from '@/room/RoomLayout';
import type { LinkState } from '@/room/ReconnectBanner';

interface Props {
  meetingId: string;
  productName: string;
  customerName: string;
  notice: string | null;
  onLeave: () => void;
}

export function LiveRoom({ meetingId, productName, customerName, notice, onLeave }: Props) {
  const [state, dispatch] = useReducer(meetingReducer, initialMeetingState);
  // Arrow commands from the agent go on to the Helper extension (set below, once the Helper hook exists).
  const arrowToHelper = useRef<((m: ArrowShowMessage | ArrowClearMessage) => void) | null>(null);
  const { send, sendChat } = useProtocol((message) => {
    if (message.type === 'arrow.show' || message.type === 'arrow.clear')
      arrowToHelper.current?.(message);
    dispatch({ kind: 'agent_message', message });
  });
  const [askRating, setAskRating] = useState(false);
  const helper = useHelper({ meetingId, send });
  const { sendArrow } = helper;
  useEffect(() => {
    arrowToHelper.current = sendArrow;
  }, [sendArrow]);

  const agent = useRemoteParticipants().find((p) => p.isAgent);
  // (useIsSpeaking would crash before the agent has joined, so look at everyone who is speaking.)
  const agentIsSpeaking = useSpeakingParticipants().some((p) => p.isAgent);
  const { localParticipant } = useLocalParticipant();
  const { quality } = useConnectionQualityIndicator({ participant: localParticipant });
  const connection = useConnectionState();

  const screenTracks = useTracks([Track.Source.ScreenShare]);
  const myScreen = screenTracks.find((t) => isTrackReference(t) && t.participant.isLocal);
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

  // The customer pressed Leave: send the rating (if any), give it a moment to arrive, then leave.
  const submitRating = useCallback(
    async (stars: number, comment: string) => {
      await send({ ...envelope(), type: 'rating', stars, ...(comment ? { comment } : {}) });
      await new Promise((resolve) => setTimeout(resolve, 400));
      onLeave();
    },
    [send, onLeave],
  );

  const onSendChat = useCallback(
    async (text: string) => {
      const sent = await sendChat(text);
      if (!sent || sent.type !== 'chat') return false;
      dispatch({ kind: 'you_sent_chat', id: sent.id, text: sent.text, ts: sent.ts });
      return true;
    },
    [sendChat],
  );

  // Arrows over the shared-screen video: only while the agent guides that way and the Helper is not
  // working. When the Helper connects, the agent switches to "dom" arrows and this view goes away.
  const helperReady =
    helper.phase === 'connected' &&
    helper.state?.permitted === true &&
    helper.state.product_tab_found;
  const guideView =
    state.videoGuide && !helperReady && myScreen && isTrackReference(myScreen) ? (
      <ScreenShareView
        video={<VideoTrack trackRef={myScreen} />}
        arrow={state.arrow}
        status={<StatusChip state={presenter} agentJoined={agent !== undefined} />}
        action={
          helper.phase === 'idle' || helper.phase === 'not_installed' ? (
            <Button size="sm" variant="secondary" onClick={helper.connect}>
              Connect Helper
            </Button>
          ) : null
        }
      />
    ) : undefined;

  const agentVideo =
    agentCamera && isTrackReference(agentCamera) ? (
      <VideoTrack trackRef={agentCamera} />
    ) : undefined;
  const selfVideo =
    myCamera && isTrackReference(myCamera) && cam.enabled ? (
      <VideoTrack trackRef={myCamera} />
    ) : null;

  const layout = (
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
      onLeave={() => setAskRating(true)}
      onSendChat={onSendChat}
      helper={helper}
      guideView={guideView}
    />
  );

  return (
    <>
      {layout}
      {askRating && <RatingCard onSubmit={submitRating} onSkip={onLeave} />}
    </>
  );
}

/** The last thing Maya said, so the caption area is not empty between sentences. */
function lastMayaLine(chat: { from: 'you' | 'maya' | 'staff'; text: string }[]): string | null {
  for (let i = chat.length - 1; i >= 0; i -= 1) {
    const item = chat[i];
    if (item?.from === 'maya') return item.text;
  }
  return null;
}
