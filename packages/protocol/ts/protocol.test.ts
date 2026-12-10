// Every example in packages/protocol/examples must behave as expected.
// valid/*.json   -> must be accepted, and survive a round trip (parse -> JSON -> same data)
// invalid/*.json -> must be rejected
// The file name prefix says which format to use: message.*, page_card.* or workflow.*

import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

import { describe, expect, it } from 'vitest';

import {
  AGENT_TO_CLIENT_TYPES,
  CLIENT_TO_AGENT_TYPES,
  MESSAGE_TYPES,
  PageCardSchema,
  WorkflowSchema,
  envelope,
  isAgentToClient,
  isClientToAgent,
  parseMessage,
  safeParseMessage,
} from './index';

const examplesDir = join(import.meta.dirname, '..', 'examples');

function load(kind: 'valid' | 'invalid'): [string, unknown][] {
  const dir = join(examplesDir, kind);
  const names = readdirSync(dir)
    .filter((f) => f.endsWith('.json'))
    .sort();
  return names.map((name) => [name, JSON.parse(readFileSync(join(dir, name), 'utf8')) as unknown]);
}

function validate(name: string, data: unknown) {
  if (name.startsWith('page_card.')) return PageCardSchema.safeParse(data);
  if (name.startsWith('workflow.')) return WorkflowSchema.safeParse(data);
  return safeParseMessage(data);
}

describe('valid examples', () => {
  const examples = load('valid');
  it('has examples', () => expect(examples.length).toBeGreaterThan(0));

  it.each(examples)('%s is accepted and round-trips', (name, data) => {
    const result = validate(name, data);
    expect(result.error).toBeUndefined();
    let expected = data;
    // A workflow step without "optional" gets the default false; that is the only allowed change.
    if (name.startsWith('workflow.')) {
      const wf = structuredClone(data) as { steps: { optional?: boolean }[] };
      wf.steps.forEach((s) => (s.optional ??= false));
      expected = wf;
    }
    expect(JSON.parse(JSON.stringify(result.data))).toEqual(expected);
  });
});

describe('invalid examples', () => {
  const examples = load('invalid');
  it('has examples', () => expect(examples.length).toBeGreaterThan(0));

  it.each(examples)('%s is rejected', (name, data) => {
    expect(validate(name, data).success).toBe(false);
  });
});

describe('helpers', () => {
  it('parseMessage narrows the type by "type"', () => {
    const msg = parseMessage({ ...envelope(), type: 'chat', text: 'Hello' });
    expect(msg.type).toBe('chat');
    if (msg.type === 'chat') expect(msg.text).toBe('Hello');
  });

  it('parseMessage throws on a bad message', () => {
    expect(() => parseMessage({ ...envelope(), type: 'chat' })).toThrow();
  });

  it('every message type has a valid example', () => {
    const covered = new Set(load('valid').map(([, d]) => (d as { type?: string }).type));
    for (const type of MESSAGE_TYPES) expect(covered).toContain(type);
  });
});

describe('directions', () => {
  it('every message type has exactly one direction', () => {
    const all = [...AGENT_TO_CLIENT_TYPES, ...CLIENT_TO_AGENT_TYPES].sort();
    expect(all).toEqual([...MESSAGE_TYPES].sort());
  });

  it('sorts messages by direction', () => {
    const status = parseMessage({ ...envelope(), type: 'status', state: 'idle' });
    const chat = parseMessage({ ...envelope(), type: 'chat', text: 'hi' });
    expect([isAgentToClient(status), isClientToAgent(status)]).toEqual([true, false]);
    expect([isAgentToClient(chat), isClientToAgent(chat)]).toEqual([false, true]);
  });
});
