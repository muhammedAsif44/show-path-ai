import { beforeEach, describe, expect, it } from 'vitest';

import { clearMeeting, loadMeeting, saveMeeting } from '@/lib/session';

const meeting = {
  meetingId: '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301',
  livekitUrl: 'wss://example.livekit.cloud',
  token: 'a-token',
  customerName: 'Ravi',
  productName: 'TecBooks',
};

beforeEach(() => sessionStorage.clear());

describe('session', () => {
  it('saves in sessionStorage (this tab only), never localStorage', () => {
    saveMeeting(meeting);
    expect(sessionStorage.length).toBe(1);
    expect(localStorage.length).toBe(0);
  });

  it('loads the saved meeting for the same id', () => {
    saveMeeting(meeting);
    expect(loadMeeting(meeting.meetingId)).toEqual(meeting);
  });

  it('does not load a pass for a different meeting', () => {
    saveMeeting(meeting);
    expect(loadMeeting('11111111-2222-4333-8444-555555555555')).toBeNull();
  });

  it('forgets everything after clear', () => {
    saveMeeting(meeting);
    clearMeeting();
    expect(loadMeeting(meeting.meetingId)).toBeNull();
  });

  it('ignores damaged data', () => {
    sessionStorage.setItem('showpath.meeting', '{not json');
    expect(loadMeeting(meeting.meetingId)).toBeNull();
    sessionStorage.setItem('showpath.meeting', JSON.stringify({ token: 1 }));
    expect(loadMeeting(meeting.meetingId)).toBeNull();
  });
});
