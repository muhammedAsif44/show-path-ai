/**
 * What the room screen knows about the meeting, built from protocol messages.
 * A "reducer" is a plain function: (old state, event) -> new state. No React or LiveKit inside,
 * so it is easy to test.
 */
import type { AgentToClientMessage } from '@showpath/protocol';

import type { Box } from '@/lib/videoArrowMath';

/** What Maya is doing. "idle" from the protocol is shown as "listening". */
export type PresenterState = 'listening' | 'thinking' | 'looking' | 'speaking' | 'waiting_click';

export interface ChatItem {
  id: string;
  /** 'staff' = a person from the company's team who joined the meeting. */
  from: 'you' | 'maya' | 'staff';
  text: string;
  ts: number;
  /** The team member's name (only for 'staff'). */
  name?: string;
}

export interface PlanItemView {
  id: string;
  title: string;
  state: 'todo' | 'active' | 'done';
}

/** The arrow the agent wants shown over the shared-screen video (only "video" arrows). */
export interface VideoArrow {
  stepId: string;
  label: string;
  box: Box;
  color?: string;
}

export interface MeetingState {
  presenter: PresenterState;
  /** The sentence Maya is saying right now (shown under her tile). */
  liveCaption: string | null;
  chat: ChatItem[];
  plan: { planId: string; items: PlanItemView[] } | null;
  handoff: { state: 'requested' | 'joined'; staffName?: string } | null;
  /** The current video arrow, or null between steps / when arrows are drawn by the Helper. */
  arrow: VideoArrow | null;
  /**
   * True while the agent guides with video arrows (no Helper). It stays true between steps so the
   * shared-screen view does not flick away and back. Ends on a final arrow.clear or a "dom" arrow.
   */
  videoGuide: boolean;
}

export const initialMeetingState: MeetingState = {
  presenter: 'listening',
  liveCaption: null,
  chat: [],
  plan: null,
  handoff: null,
  arrow: null,
  videoGuide: false,
};

export type MeetingEvent =
  | { kind: 'agent_message'; message: AgentToClientMessage }
  | { kind: 'you_sent_chat'; id: string; text: string; ts: number };

const MAX_CHAT_ITEMS = 500;

function addChat(chat: ChatItem[], item: ChatItem): ChatItem[] {
  if (chat.some((c) => c.id === item.id)) return chat; // the same message twice: ignore
  return [...chat, item].slice(-MAX_CHAT_ITEMS);
}

export function meetingReducer(state: MeetingState, event: MeetingEvent): MeetingState {
  if (event.kind === 'you_sent_chat') {
    return {
      ...state,
      chat: addChat(state.chat, { id: event.id, from: 'you', text: event.text, ts: event.ts }),
    };
  }

  const message = event.message;
  switch (message.type) {
    case 'status':
      return { ...state, presenter: message.state === 'idle' ? 'listening' : message.state };
    case 'caption':
      // A team member's words, or the customer's own spoken words (sent while a team member is in
      // the meeting), go to the chat only.
      if (message.speaker === 'staff' || message.speaker === 'customer') {
        if (!message.final) return state;
        const staff = message.speaker === 'staff';
        return {
          ...state,
          chat: addChat(state.chat, {
            id: message.id,
            from: staff ? 'staff' : 'you',
            text: message.text,
            ts: message.ts,
            ...(staff && state.handoff?.staffName ? { name: state.handoff.staffName } : {}),
          }),
        };
      }
      // Words that are still being spoken go under Maya's tile. Finished sentences also go to the chat.
      return message.final
        ? {
            ...state,
            liveCaption: null,
            chat: addChat(state.chat, {
              id: message.id,
              from: 'maya',
              text: message.text,
              ts: message.ts,
            }),
          }
        : { ...state, liveCaption: message.text };
    case 'plan.update':
      return { ...state, plan: { planId: message.plan_id, items: message.items } };
    case 'handoff':
      return {
        ...state,
        handoff:
          message.state === 'ended'
            ? null
            : {
                state: message.state,
                ...(message.staff_name ? { staffName: message.staff_name } : {}),
              },
      };
    case 'arrow.show': {
      // "dom" arrows are drawn by the Helper (LiveRoom passes them on). "video" arrows are drawn
      // here, over the shared screen, using the 0-1 box the agent found.
      const box = message.target.box;
      if (message.mode === 'video' && box && box.length === 4) {
        return {
          ...state,
          videoGuide: true,
          arrow: {
            stepId: message.step_id,
            label: message.label,
            color: message.color,
            box: [box[0] ?? 0, box[1] ?? 0, box[2] ?? 0, box[3] ?? 0],
          },
        };
      }
      return { ...state, arrow: null, videoGuide: false };
    }
    case 'arrow.clear':
      // A clear for one step only removes that step's arrow. A clear for everything ends the guide.
      if (message.step_id !== undefined) {
        return state.arrow?.stepId === message.step_id ? { ...state, arrow: null } : state;
      }
      return { ...state, arrow: null, videoGuide: false };
  }
}
