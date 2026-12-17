/**
 * Helpers for the booking page: group free times by day, in the visitor's own time zone.
 * The API sends UTC times; the browser's Intl turns them into local days and clock times.
 */

export interface SlotDay {
  /** "2026-12-18": the local date, used as a stable key. */
  key: string;
  /** "Fri 18 Dec": short label for the day button. */
  label: string;
  /** The UTC start times (as sent by the API) on this local day, in order. */
  slots: string[];
}

/** The visitor's time zone, e.g. "Asia/Kolkata". Falls back to UTC if the browser hides it. */
export function localZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
}

/**
 * True when two zones show the same clock time (e.g. "Asia/Calcutta" and "Asia/Kolkata").
 * Checked in January and July, so summer time differences count.
 */
export function sameClock(a: string, b: string): boolean {
  const clock = (zone: string, iso: string) =>
    new Intl.DateTimeFormat('en-GB', {
      timeZone: zone,
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(new Date(iso));
  try {
    return ['2026-01-15T12:00:00Z', '2026-07-15T12:00:00Z'].every(
      (iso) => clock(a, iso) === clock(b, iso),
    );
  } catch {
    return a === b; // a zone name the browser does not know
  }
}

function dateKey(date: Date, timeZone: string): string {
  // en-CA formats dates as YYYY-MM-DD.
  return new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}

/** Group UTC slot times into local days, earliest first. Bad times are skipped. */
export function groupSlots(slots: string[], timeZone: string = localZone()): SlotDay[] {
  const dayLabel = new Intl.DateTimeFormat('en-GB', {
    timeZone,
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  });
  const days = new Map<string, SlotDay>();
  const sorted = slots
    .map((iso) => ({ iso, date: new Date(iso) }))
    .filter(({ date }) => !Number.isNaN(date.getTime()))
    .sort((a, b) => a.date.getTime() - b.date.getTime());
  for (const { iso, date } of sorted) {
    const key = dateKey(date, timeZone);
    let day = days.get(key);
    if (!day) {
      day = { key, label: dayLabel.format(date), slots: [] };
      days.set(key, day);
    }
    day.slots.push(iso);
  }
  return [...days.values()];
}

/** "10:30" (24-hour clock) in the given zone. */
export function timeLabel(iso: string, timeZone: string = localZone()): string {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(iso));
}

/** "Friday 18 December 2026, 10:30" in the given zone. */
export function longLabel(iso: string, timeZone: string = localZone()): string {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone,
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(iso));
}

/** The 6-digit code from what the visitor typed or pasted ("123 456" works too). */
export function cleanCode(text: string): string {
  return text.replace(/\D/g, '').slice(0, 6);
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Simple check before sending; the server checks again. */
export function looksLikeEmail(text: string): boolean {
  return EMAIL.test(text.trim());
}
