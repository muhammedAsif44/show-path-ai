// Public entry point of @showpath/protocol for TypeScript (meet, admin, helper).
// The schemas and types come from ./generated/schemas.ts (run `pnpm protocol:gen`).
// This file only adds small helpers on top.

import { z } from 'zod';

import {
  AGENT_TO_CLIENT_TYPES,
  CLIENT_TO_AGENT_TYPES,
  MessageSchema,
  type Message,
} from './generated/schemas';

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

/** A message the AI agent sends to the browser. */
export type AgentToClientMessage = Extract<
  Message,
  { type: (typeof AGENT_TO_CLIENT_TYPES)[number] }
>;
/** A message the browser sends to the AI agent. */
export type ClientToAgentMessage = Extract<
  Message,
  { type: (typeof CLIENT_TO_AGENT_TYPES)[number] }
>;

const agentTypes: ReadonlySet<string> = new Set(AGENT_TO_CLIENT_TYPES);
const clientTypes: ReadonlySet<string> = new Set(CLIENT_TO_AGENT_TYPES);

export function isAgentToClient(message: Message): message is AgentToClientMessage {
  return agentTypes.has(message.type);
}

export function isClientToAgent(message: Message): message is ClientToAgentMessage {
  return clientTypes.has(message.type);
}

// Meeting page <-> Helper extension bridge (see ./bridge.ts).
export * from './bridge';
