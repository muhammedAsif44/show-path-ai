/**
 * Messages between the extension's own parts (content script, background, popup).
 * They never leave the browser. Protocol messages inside are still checked with Zod.
 */
import {
  ArrowClearMessageSchema,
  ArrowShowMessageSchema,
  ClickMessageSchema,
  HelperStateSchema,
  PageChangedMessageSchema,
  PageSnapshotMessageSchema,
} from '@showpath/protocol';
import { z } from 'zod';

/** Content script -> background. */
export const ContentToBackgroundSchema = z.discriminatedUnion('kind', [
  /** "I just started in this frame. Should I work?" The answer is a BackgroundToContent message. */
  z.object({ kind: z.literal('content.hello') }),
  z.object({
    kind: z.literal('content.event'),
    message: z.discriminatedUnion('type', [
      PageSnapshotMessageSchema,
      PageChangedMessageSchema,
      ClickMessageSchema,
    ]),
  }),
]);
export type ContentToBackground = z.infer<typeof ContentToBackgroundSchema>;

/** Background -> content script. */
export const BackgroundToContentSchema = z.discriminatedUnion('kind', [
  z.object({ kind: z.literal('start') }),
  z.object({ kind: z.literal('stop') }),
  z.object({ kind: z.literal('ping') }),
  z.object({
    kind: z.literal('arrow'),
    message: z.discriminatedUnion('type', [ArrowShowMessageSchema, ArrowClearMessageSchema]),
  }),
]);
export type BackgroundToContent = z.infer<typeof BackgroundToContentSchema>;

/** Popup -> background. */
export const PopupToBackgroundSchema = z.object({ kind: z.literal('popup.get_state') });

export const PopupStateSchema = z.object({
  state: HelperStateSchema,
  /** True when a Meet page is connected right now. */
  connected: z.boolean(),
  /** The match pattern the user is asked to allow, or null when there is no meeting. */
  pattern: z.string().nullable(),
  domain: z.string().nullable(),
});
export type PopupState = z.infer<typeof PopupStateSchema>;
