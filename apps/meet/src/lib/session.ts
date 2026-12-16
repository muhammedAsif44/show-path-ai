/**
 * Remembers the LiveKit pass between the join page and the room page.
 * sessionStorage lives only in this browser tab and is cleared when the tab closes,
 * so a token is never kept around on the laptop (localStorage would keep it).
 */
import { z } from 'zod';

const KEY = 'showpath.meeting';

const StoredSchema = z.object({
  meetingId: z.string().uuid(),
  livekitUrl: z.string().min(1),
  token: z.string().min(1),
  customerName: z.string(),
  productName: z.string(),
  mode: z.enum(['customer', 'teach']).optional(),
  presenterName: z.string().optional(),
});
export type StoredMeeting = z.infer<typeof StoredSchema>;

export function saveMeeting(meeting: StoredMeeting): void {
  sessionStorage.setItem(KEY, JSON.stringify(meeting));
}

/** The saved meeting for this id, or null if there is none (for example after closing the tab). */
export function loadMeeting(meetingId: string): StoredMeeting | null {
  const raw = sessionStorage.getItem(KEY);
  if (!raw) return null;
  try {
    const parsed = StoredSchema.safeParse(JSON.parse(raw));
    return parsed.success && parsed.data.meetingId === meetingId ? parsed.data : null;
  } catch {
    return null;
  }
}

export function clearMeeting(): void {
  sessionStorage.removeItem(KEY);
}
