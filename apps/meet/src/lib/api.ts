/**
 * Calls to the Showpath API. Every answer is checked with Zod, so the UI never trusts the network.
 * Errors become ApiError with a `kind`, so screens can show the right message.
 */
import { z } from 'zod';

import { API_URL } from '@/lib/config';

export const LANGUAGES = ['en', 'ml', 'hi'] as const;
export type Language = (typeof LANGUAGES)[number];

/** Used when the product has no roles of its own. "other" means "not sure": the AI asks. */
export const ROLES = ['accountant', 'sales', 'admin', 'other'] as const;
/** A role key of the product, for example "accountant" (the company can add its own). */
export type Role = string;
const RoleOptionSchema = z.object({ key: z.string(), name: z.string() });
export type RoleOption = z.infer<typeof RoleOptionSchema>;

const InviteInfoSchema = z.object({
  product_name: z.string(),
  product_slug: z.string(),
  customer_name: z.string(),
  role: z.string().nullable(),
  language: z.enum(LANGUAGES).nullable(),
  needs_role: z.boolean(),
  roles: z.array(RoleOptionSchema).default([]),
  mode: z.enum(['customer', 'teach']).default('customer'),
  presenter_name: z.string().default('Maya'),
  expires_at: z.string(),
  /** Set for a booked meeting: the link works only from this time. */
  opens_at: z.string().nullable().default(null),
});
export type InviteInfo = z.infer<typeof InviteInfoSchema>;

const MeetingCreatedSchema = z.object({
  meeting_id: z.string().uuid(),
  livekit_url: z.string().min(1),
  token: z.string().min(1),
  mode: z.enum(['customer', 'teach']).default('customer'),
  presenter_name: z.string().default('Maya'),
});
export type MeetingCreated = z.infer<typeof MeetingCreatedSchema>;

export type ApiErrorKind =
  | 'invite_invalid' // 404: unknown, changed or expired link
  | 'not_found' // 404 on a booking page: no such page, or no free hours set
  | 'conflict' // 409: the server said no, with a message to show (e.g. "That code is not right")
  | 'invalid_input' // 422: a form value was rejected
  | 'server' // 502 / 5xx: try again
  | 'network' // no connection to the API
  | 'unexpected'; // anything else, including an answer we cannot read

export class ApiError extends Error {
  constructor(
    readonly kind: ApiErrorKind,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function post<T>(path: string, body: unknown, schema: z.ZodType<T>): Promise<T> {
  return send('POST', path, body, schema, 'invite_invalid');
}

/** One API call. `notFound` is the error kind a 404 becomes on this page. */
async function send<T>(
  method: 'GET' | 'POST',
  path: string,
  body: unknown,
  schema: z.ZodType<T>,
  notFound: ApiErrorKind,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(
      `${API_URL}${path}`,
      method === 'GET'
        ? { method }
        : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    );
  } catch {
    throw new ApiError('network', 'Could not reach the Showpath server.');
  }

  if (response.status === 404) throw new ApiError(notFound, 'Not found or expired');
  if (response.status === 409) throw new ApiError('conflict', await detailOf(response));
  if (response.status === 422) throw new ApiError('invalid_input', await detailOf(response));
  if (response.status >= 500)
    throw new ApiError('server', 'The server could not start the meeting.');
  if (!response.ok) throw new ApiError('unexpected', `Unexpected answer (${response.status})`);

  const parsed = schema.safeParse(await response.json().catch(() => null));
  if (!parsed.success)
    throw new ApiError('unexpected', 'The server sent an answer we cannot read.');
  return parsed.data;
}

/** The API's 422 text, if it is a simple message like "role is required". */
async function detailOf(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === 'string' ? detail : 'Please check the form and try again.';
}

/** Ask the API who an invite code belongs to, to prefill the join form. */
export function lookupInvite(code: string): Promise<InviteInfo> {
  return post('/invites/lookup', { code }, InviteInfoSchema);
}

export interface JoinChoices {
  customerName: string;
  language: Language;
  role?: Role;
}

/** Start (or rejoin) the meeting for an invite. Returns the LiveKit address and the customer's token. */
export function createMeeting(code: string, choices: JoinChoices): Promise<MeetingCreated> {
  return post(
    '/meetings',
    {
      invite_code: code,
      customer_name: choices.customerName,
      language: choices.language,
      ...(choices.role ? { role: choices.role } : {}),
    },
    MeetingCreatedSchema,
  );
}

// ---- Booking a meeting time (public page, no login) ----

const BookingPageSchema = z.object({
  product_name: z.string(),
  timezone: z.string(),
  slot_minutes: z.number().int().positive(),
  slots: z.array(z.string()), // free start times, in UTC (ISO text)
});
export type BookingPage = z.infer<typeof BookingPageSchema>;

const BookingStartedSchema = z.object({ booking_id: z.string().uuid() });

const BookingDoneSchema = z.object({
  starts_at: z.string(),
  ends_at: z.string(),
  join_url: z.string().url(),
});
export type BookingDone = z.infer<typeof BookingDoneSchema>;

const bookPath = (slug: string) => `/book/${encodeURIComponent(slug)}`;

/** Free times for a product's booking page. 404 (`not_found`) if the page is off. */
export function getBookingPage(slug: string): Promise<BookingPage> {
  return send('GET', bookPath(slug), null, BookingPageSchema, 'not_found');
}

/** Hold a time and email a 6-digit code. Returns the booking id for the code step. */
export async function startBooking(
  slug: string,
  choice: { name: string; email: string; startsAt: string },
): Promise<string> {
  const started = await send(
    'POST',
    `${bookPath(slug)}/start`,
    { name: choice.name, email: choice.email, starts_at: choice.startsAt },
    BookingStartedSchema,
    'not_found',
  );
  return started.booking_id;
}

/** Check the emailed code. On success the booking is confirmed and the invite is emailed. */
export function verifyBooking(slug: string, bookingId: string, code: string): Promise<BookingDone> {
  return send(
    'POST',
    `${bookPath(slug)}/verify`,
    { booking_id: bookingId, code },
    BookingDoneSchema,
    'not_found',
  );
}
