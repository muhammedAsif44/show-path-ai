// Public entry point of @showpath/protocol for TypeScript (meet, admin, helper).
// The schemas and types come from ./generated/schemas.ts (run `pnpm protocol:gen`).
// This file only adds small helpers on top.

import { z } from 'zod';

import { MessageSchema, type Message } from './generated/schemas';

export * from './generated/schemas';

/** Check a message and return it typed. Throws a ZodError if it is not valid. */
export function parseMessage(data: unknown): Message {
  return MessageSchema.parse(data);
}

/** Like parseMessage, but never throws: returns { success, data } or { success, error }. */
export function safeParseMessage(data: unknown): z.ZodSafeParseResult<Message> {
  return MessageSchema.safeParse(data);
}

/** The fields every message has. Fill them in when you create a new message. */
export function envelope(): { v: 1; id: string; ts: number } {
  return { v: 1, id: crypto.randomUUID(), ts: Date.now() };
}
