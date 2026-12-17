import type { ReactNode } from 'react';

import { Button } from '@/components/ui/button';
import { Captions } from '@/room/Captions';
import { ConnectionBadge, type Quality } from '@/room/ConnectionBadge';
import { ControlBar } from '@/room/ControlBar';
import { HelperStatus, helperHint, type HelperView } from '@/room/HelperStatus';
import type { MeetingState, PresenterState } from '@/room/meetingState';
import { ReconnectBanner, type LinkState } from '@/room/ReconnectBanner';
import { SelfTile } from '@/room/SelfTile';
import { SidePanel } from '@/room/SidePanel';
import { Stage } from '@/room/Stage';

export interface RoomLayoutProps {
  productName: string;
  customerName: string;
  presenter: PresenterState;
  agentJoined: boolean;
  agentVideo?: ReactNode;
  selfVideo: ReactNode | null;
  caption: string | null;
  chat: MeetingState['chat'];
  plan: MeetingState['plan'];
  handoff: MeetingState['handoff'];
  link: LinkState;
  quality: Quality;
  micOn: boolean;
  camOn: boolean;
  micPending?: boolean;
  camPending?: boolean;
  shareOn: boolean;
  sharePending?: boolean;
  /** Friendly message when sharing stopped or was refused, shown with a Share again button. */
  shareNotice?: string | null;
  /** A problem the customer should know about, for example "microphone blocked". */
  notice?: string | null;
  onToggleMic: () => void;
  onToggleCam: () => void;
  onToggleShare: () => void;
  onLeave: () => void;
  onSendChat: (text: string) => Promise<boolean>;
  /** Showpath Helper (Chrome extension) status. Leave out to hide it. */
  helper?: HelperView;
  /**
   * The customer's own shared screen with arrows drawn on it (ScreenShareView). When given, it is
   * shown large instead of Maya's stage. Used when the Helper extension is not connected.
   */
  guideView?: ReactNode;
}

/**
 * The whole meeting screen. It only draws what it is given (no LiveKit inside),
 * so the same layout is used by the real room and by the /dev/room preview.
 */
export function RoomLayout(props: RoomLayoutProps) {
  const handoffText =
    props.handoff?.state === 'requested'
      ? 'Maya asked a teammate to join. Please stay in the meeting.'
      : props.handoff?.state === 'joined'
        ? `${props.handoff.staffName ?? 'A teammate'} has joined the meeting.`
        : null;

  const helpHint = props.helper ? helperHint(props.helper) : null;

  return (
    <>
      <p className="grid min-h-dvh place-items-center p-8 text-center text-lg lg:hidden">
        Please join from a laptop or desktop computer. Screen sharing does not work on phones.
      </p>

      <div className="hidden h-dvh flex-col lg:flex">
        <ReconnectBanner state={props.link} />

        <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_23rem] gap-6 p-6">
          <div className="flex min-h-0 flex-col gap-4">
            <header className="flex items-center justify-between px-2">
              <div className="flex items-center gap-3">
                <span
                  aria-hidden="true"
                  className="grid size-9 place-items-center rounded-xl bg-primary text-lg font-semibold text-primary-foreground"
                >
                  S
                </span>
                <div>
                  <p className="font-semibold leading-tight">Showpath</p>
                  <p className="text-sm leading-tight text-muted-foreground">
                    {props.productName} onboarding
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-6">
                {props.helper && <HelperStatus helper={props.helper} />}
                <ConnectionBadge quality={props.quality} />
              </div>
            </header>

            {(handoffText || props.notice || props.shareNotice || helpHint) && (
              <div className="space-y-2">
                {handoffText && (
                  <p role="status" className="rounded-xl bg-secondary px-4 py-2.5 font-medium">
                    {handoffText}
                  </p>
                )}
                {helpHint && (
                  <p
                    role="status"
                    data-testid="helper-hint"
                    className="rounded-xl bg-secondary px-4 py-2.5 font-medium"
                  >
                    {helpHint}
                  </p>
                )}
                {props.shareNotice && (
                  <div
                    role="status"
                    data-testid="share-notice"
                    className="flex items-center justify-between gap-3 rounded-xl bg-secondary px-4 py-2.5 font-medium"
                  >
                    <span>{props.shareNotice}</span>
                    <Button size="sm" onClick={props.onToggleShare} disabled={props.sharePending}>
                      Share again
                    </Button>
                  </div>
                )}
                {props.notice && (
                  <p
                    role="alert"
                    className="rounded-xl bg-destructive px-4 py-2.5 font-medium text-white"
                  >
                    {props.notice}
                  </p>
                )}
              </div>
            )}

            {props.guideView ?? (
              <Stage
                state={props.presenter}
                agentJoined={props.agentJoined}
                video={props.agentVideo}
                selfTile={<SelfTile name={props.customerName} video={props.selfVideo} />}
              />
            )}
            <Captions text={props.caption} />
            <ControlBar
              micOn={props.micOn}
              camOn={props.camOn}
              micPending={props.micPending}
              camPending={props.camPending}
              shareOn={props.shareOn}
              sharePending={props.sharePending}
              onToggleShare={props.onToggleShare}
              onToggleMic={props.onToggleMic}
              onToggleCam={props.onToggleCam}
              onLeave={props.onLeave}
            />
          </div>

          <aside
            aria-label="Chat and plan"
            className="min-h-0 overflow-hidden rounded-[1.75rem] border bg-card"
          >
            <SidePanel chat={props.chat} plan={props.plan} onSendChat={props.onSendChat} />
          </aside>
        </div>
      </div>
    </>
  );
}
