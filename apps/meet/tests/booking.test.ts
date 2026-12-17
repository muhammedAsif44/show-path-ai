import { describe, expect, it } from 'vitest';

import {
  cleanCode,
  groupSlots,
  longLabel,
  looksLikeEmail,
  sameClock,
  timeLabel,
} from '@/lib/booking';

describe('groupSlots', () => {
  it('groups UTC times into local days, in order', () => {
    const slots = [
      '2026-12-18T05:00:00Z', // 10:30 in India, Fri 18
      '2026-12-17T19:00:00Z', // 00:30 in India, Fri 18 (a different UTC day)
      '2026-12-17T04:30:00Z', // 10:00 in India, Thu 17
    ];
    const days = groupSlots(slots, 'Asia/Kolkata');
    expect(days.map((d) => d.key)).toEqual(['2026-12-17', '2026-12-18']);
    expect(days[0]?.label).toBe('Thu 17 Dec');
    expect(days[1]?.slots).toEqual(['2026-12-17T19:00:00Z', '2026-12-18T05:00:00Z']);
  });

  it('uses the visitor zone, so the same time can fall on another day', () => {
    const days = groupSlots(['2026-12-17T19:00:00Z'], 'Europe/London');
    expect(days[0]?.key).toBe('2026-12-17');
  });

  it('skips times it cannot read', () => {
    expect(groupSlots(['not a time'], 'UTC')).toEqual([]);
  });
});

describe('labels', () => {
  it('shows local clock times', () => {
    expect(timeLabel('2026-12-18T05:00:00Z', 'Asia/Kolkata')).toBe('10:30');
    expect(longLabel('2026-12-18T05:00:00Z', 'Asia/Kolkata')).toMatch(
      /Friday,? 18 December 2026,? (at )?10:30/,
    );
  });
});

describe('form helpers', () => {
  it('keeps only 6 digits of a code', () => {
    expect(cleanCode(' 123 456 ')).toBe('123456');
    expect(cleanCode('12345678')).toBe('123456');
  });

  it('checks the email shape', () => {
    expect(looksLikeEmail('ravi@example.com')).toBe(true);
    expect(looksLikeEmail('ravi@')).toBe(false);
  });
});

describe('sameClock', () => {
  it('treats old and new names of one zone as the same', () => {
    expect(sameClock('Asia/Calcutta', 'Asia/Kolkata')).toBe(true);
    expect(sameClock('Asia/Kolkata', 'Europe/London')).toBe(false);
    expect(sameClock('No/Such_Zone', 'Asia/Kolkata')).toBe(false);
  });
});
