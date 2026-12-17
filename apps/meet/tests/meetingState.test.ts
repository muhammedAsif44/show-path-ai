import { envelope, type AgentToClientMessage } from '@showpath/protocol';
import { describe, expect, it } from 'vitest';

import { initialMeetingState, meetingReducer, type MeetingState } from '@/room/meetingState';

const fromAgent = (state: MeetingState, message: AgentToClientMessage) =>
  meetingReducer(state, { kind: 'agent_message', message });

describe('meetingReducer', () => {
  it('maps status messages, and shows "idle" as listening', () => {
    let state = fromAgent(initialMeetingState, {
      ...envelope(),
      type: 'status',
      state: 'thinking',
    });
    expect(state.presenter).toBe('thinking');
    state = fromAgent(state, { ...envelope(), type: 'status', state: 'waiting_click' });
    expect(state.presenter).toBe('waiting_click');
    state = fromAgent(state, { ...envelope(), type: 'status', state: 'idle' });
    expect(state.presenter).toBe('listening');
  });

  it('shows unfinished captions under the tile and finished ones in the chat', () => {
    let state = fromAgent(initialMeetingState, {
      ...envelope(),
      type: 'caption',
      text: 'Click Sa',
      lang: 'en',
      final: false,
    });
    expect(state.liveCaption).toBe('Click Sa');
    expect(state.chat).toHaveLength(0);

    state = fromAgent(state, {
      ...envelope(),
      type: 'caption',
      text: 'Click Sales on the left.',
      lang: 'en',
      final: true,
    });
    expect(state.liveCaption).toBeNull();
    expect(state.chat).toMatchObject([{ from: 'maya', text: 'Click Sales on the left.' }]);
  });

  it('ignores the same message id twice', () => {
    const caption: AgentToClientMessage = {
      ...envelope(),
      type: 'caption',
      text: 'Hello',
      lang: 'en',
      final: true,
    };
    const once = fromAgent(initialMeetingState, caption);
    expect(fromAgent(once, caption).chat).toHaveLength(1);
  });

  it('keeps what the customer typed', () => {
    const state = meetingReducer(initialMeetingState, {
      kind: 'you_sent_chat',
      id: 'abc',
      text: 'How do I create an invoice?',
      ts: 1,
    });
    expect(state.chat).toMatchObject([{ from: 'you', text: 'How do I create an invoice?' }]);
  });

  it('stores the plan and the handoff', () => {
    let state = fromAgent(initialMeetingState, {
      ...envelope(),
      type: 'plan.update',
      plan_id: 'accountant-basics',
      items: [{ id: 'a', title: 'Create a customer', state: 'active' }],
    });
    expect(state.plan?.items[0]?.title).toBe('Create a customer');

    state = fromAgent(state, {
      ...envelope(),
      type: 'handoff',
      state: 'joined',
      staff_name: 'Priya',
    });
    expect(state.handoff).toEqual({ state: 'joined', staffName: 'Priya' });
    state = fromAgent(state, { ...envelope(), type: 'handoff', state: 'ended' });
    expect(state.handoff).toBeNull();
  });

  it('puts staff and customer captions in the chat, never under the tile', () => {
    let state = fromAgent(initialMeetingState, {
      ...envelope(),
      type: 'handoff',
      state: 'joined',
      staff_name: 'Anu',
    });
    state = fromAgent(state, {
      ...envelope(),
      type: 'caption',
      text: 'Refunds are under Bill',
      lang: 'en',
      final: false,
      speaker: 'staff',
    });
    expect(state.chat).toHaveLength(0);
    expect(state.liveCaption).toBeNull();
    state = fromAgent(state, {
      ...envelope(),
      type: 'caption',
      text: 'Refunds are under Billing.',
      lang: 'en',
      final: true,
      speaker: 'staff',
    });
    state = fromAgent(state, {
      ...envelope(),
      type: 'caption',
      text: 'Thank you',
      lang: 'en',
      final: true,
      speaker: 'customer',
    });
    expect(state.chat.map((c) => [c.from, c.name, c.text])).toEqual([
      ['staff', 'Anu', 'Refunds are under Billing.'],
      ['you', undefined, 'Thank you'],
    ]);
  });

  describe('arrows', () => {
    const videoArrow = (
      stepId: string,
      box: number[] = [0.5, 0.5, 0.1, 0.05],
    ): AgentToClientMessage => ({
      ...envelope(),
      type: 'arrow.show',
      step_id: stepId,
      label: 'Click here',
      mode: 'video',
      target: { box },
    });

    it('keeps a "video" arrow with its 0-1 box and starts the video guide', () => {
      const state = fromAgent(initialMeetingState, videoArrow('s1'));
      expect(state.arrow).toEqual({
        stepId: 's1',
        label: 'Click here',
        box: [0.5, 0.5, 0.1, 0.05],
      });
      expect(state.videoGuide).toBe(true);
    });

    it('a "dom" arrow is drawn by the Helper, so the video guide ends', () => {
      let state = fromAgent(initialMeetingState, videoArrow('s1'));
      state = fromAgent(state, {
        ...envelope(),
        type: 'arrow.show',
        step_id: 's1',
        label: 'Click here',
        mode: 'dom',
        target: { text: 'Sales' },
      });
      expect(state.arrow).toBeNull();
      expect(state.videoGuide).toBe(false);
    });

    it('a "video" arrow without a box is ignored (nothing to draw)', () => {
      const state = fromAgent(initialMeetingState, {
        ...envelope(),
        type: 'arrow.show',
        step_id: 's1',
        label: 'x',
        mode: 'video',
        target: { text: 'Sales' },
      });
      expect(state.arrow).toBeNull();
    });

    it('clearing one step removes only its arrow and keeps the video guide between steps', () => {
      let state = fromAgent(initialMeetingState, videoArrow('s1'));
      state = fromAgent(state, { ...envelope(), type: 'arrow.clear', step_id: 'other' });
      expect(state.arrow?.stepId).toBe('s1');
      state = fromAgent(state, { ...envelope(), type: 'arrow.clear', step_id: 's1' });
      expect(state.arrow).toBeNull();
      expect(state.videoGuide).toBe(true);
    });

    it('a clear for everything ends the guide', () => {
      let state = fromAgent(initialMeetingState, videoArrow('s1'));
      state = fromAgent(state, { ...envelope(), type: 'arrow.clear' });
      expect(state.arrow).toBeNull();
      expect(state.videoGuide).toBe(false);
    });
  });
});
