// The "bridge": messages between the meeting page (apps/meet) and the Showpath Helper extension.
// This is NOT the LiveKit data channel. It travels over a Chrome extension port
// (chrome.runtime.connect from the meeting page, allowed by "externally_connectable").
// The protocol messages inside (arrow.show, page.snapshot, ...) are the normal ones from
// ./generated/schemas, so they are checked with the same Zod validators.

import { z } from 'zod';

import {
  ArrowClearMessageSchema,
  ArrowShowMessageSchema,
  ClickMessageSchema,
  PageChangedMessageSchema,
  PageSnapshotMessageSchema,
} from './generated/schemas';

/**
 * A website host, optionally with a port: "app.example.com" or "localhost:3000".
 * No scheme, path or wildcard. The Helper asks the user for permission for exactly this host.
 */
export const ProductDomainSchema = z
  .string()
  .max(253)
  .regex(
    /^(?=.{1,253}(?::\d{1,5})?$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*(:\d{1,5})?$/i,
    'Expected a host like app.example.com or localhost:3000',
  );

/** Meeting page -> Helper. */
export const MeetToHelperSchema = z.discriminatedUnion('kind', [
  z.object({
    kind: z.literal('hello'),
    meeting_id: z.string().uuid(),
    product_domain: ProductDomainSchema,
  }),
  z.object({ kind: z.literal('end') }),
  /** Sent every 20 seconds so the extension's background worker stays awake and the page learns the state. */
  z.object({ kind: z.literal('ping') }),
  z.object({
    kind: z.literal('arrow'),
    message: z.discriminatedUnion('type', [ArrowShowMessageSchema, ArrowClearMessageSchema]),
  }),
]);
export type MeetToHelper = z.infer<typeof MeetToHelperSchema>;

/** What the Helper knows about itself. */
export const HelperStateSchema = z.object({
  /** A meeting is active (a "hello" was received and no "end" yet). */
  active: z.boolean(),
  /** The user allowed the Helper on the product domain. */
  permitted: z.boolean(),
  /** A tab of the product domain is open and the content script runs in it. */
  product_tab_found: z.boolean(),
});
export type HelperState = z.infer<typeof HelperStateSchema>;

/** Helper -> meeting page. */
export const HelperToMeetSchema = z.discriminatedUnion('kind', [
  z.object({ kind: z.literal('state'), state: HelperStateSchema }),
  z.object({
    kind: z.literal('event'),
    message: z.discriminatedUnion('type', [
      PageSnapshotMessageSchema,
      PageChangedMessageSchema,
      ClickMessageSchema,
    ]),
  }),
]);
export type HelperToMeet = z.infer<typeof HelperToMeetSchema>;
