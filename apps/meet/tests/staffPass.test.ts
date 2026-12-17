import { describe, expect, it } from 'vitest';

import { readStaffPass } from '@/lib/staffPass';

const TOKEN = 'eyJhbGciOiJIUzI1NiJ9.staff-token-for-tests';

describe('readStaffPass', () => {
  it('reads the token, LiveKit address and customer name after #', () => {
    const hash = `#${new URLSearchParams({ token: TOKEN, url: 'wss://lk.example', name: 'Ravi Kumar' }).toString()}`;
    expect(readStaffPass(hash)).toEqual({
      token: TOKEN,
      url: 'wss://lk.example',
      name: 'Ravi Kumar',
    });
  });

  it('refuses a missing token or a non-LiveKit address', () => {
    expect(readStaffPass('')).toBeNull();
    expect(readStaffPass(`#token=${TOKEN}&url=https://evil.example`)).toBeNull();
    expect(readStaffPass('#token=short&url=wss://lk.example')).toBeNull();
  });
});
