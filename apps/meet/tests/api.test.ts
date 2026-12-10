import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError, createMeeting, lookupInvite } from '@/lib/api';

const CODE = 'c'.repeat(43);
const INFO = {
  product_name: 'TecBooks',
  product_slug: 'tecbooks',
  customer_name: 'Ravi Kumar',
  role: null,
  language: 'en',
  needs_role: true,
  expires_at: '2026-12-20T00:00:00Z',
};
const MEETING = {
  meeting_id: '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301',
  livekit_url: 'wss://example.livekit.cloud',
  token: 'a-token',
};

function respond(status: number, body: unknown = {}) {
  const fetchMock = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

async function kindOf(promise: Promise<unknown>): Promise<string> {
  try {
    await promise;
  } catch (error) {
    return error instanceof ApiError ? error.kind : 'not-an-ApiError';
  }
  return 'no-error';
}

afterEach(() => vi.unstubAllGlobals());

describe('lookupInvite', () => {
  it('posts the code in the body (never in the URL)', async () => {
    const fetchMock = respond(200, INFO);
    const info = await lookupInvite(CODE);
    expect(info.product_name).toBe('TecBooks');
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('http://localhost:8000/invites/lookup');
    expect(url).not.toContain(CODE);
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body as string)).toEqual({ code: CODE });
  });

  it('turns 404 into invite_invalid', async () => {
    respond(404, { detail: 'Invite not found or expired' });
    expect(await kindOf(lookupInvite(CODE))).toBe('invite_invalid');
  });

  it('turns 5xx into server', async () => {
    respond(502, { detail: 'x' });
    expect(await kindOf(lookupInvite(CODE))).toBe('server');
  });

  it('turns a failed connection into network', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    expect(await kindOf(lookupInvite(CODE))).toBe('network');
  });

  it('does not trust an answer with the wrong shape', async () => {
    respond(200, { product_name: 'TecBooks' });
    expect(await kindOf(lookupInvite(CODE))).toBe('unexpected');
  });
});

describe('createMeeting', () => {
  it('sends the invite code and the form choices, and returns the LiveKit pass', async () => {
    const fetchMock = respond(201, MEETING);
    const meeting = await createMeeting(CODE, {
      customerName: 'Ravi',
      language: 'ml',
      role: 'sales',
    });
    expect(meeting.token).toBe('a-token');
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('http://localhost:8000/meetings');
    expect(JSON.parse(init.body as string)).toEqual({
      invite_code: CODE,
      customer_name: 'Ravi',
      language: 'ml',
      role: 'sales',
    });
  });

  it('leaves the role out when the invite already has one', async () => {
    const fetchMock = respond(201, MEETING);
    await createMeeting(CODE, { customerName: 'Ravi', language: 'en' });
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(JSON.parse(init.body as string)).not.toHaveProperty('role');
  });

  it('never sends an email', async () => {
    const fetchMock = respond(201, MEETING);
    await createMeeting(CODE, { customerName: 'Ravi', language: 'en' });
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.body as string).not.toContain('email');
  });

  it('maps 422 to invalid_input and keeps the API message', async () => {
    respond(422, { detail: 'role is required' });
    try {
      await createMeeting(CODE, { customerName: 'Ravi', language: 'en' });
      expect.unreachable();
    } catch (error) {
      expect(error).toMatchObject({ kind: 'invalid_input', message: 'role is required' });
    }
  });

  it('maps 502 to server', async () => {
    respond(502, { detail: 'Could not start the meeting. Please try again.' });
    expect(await kindOf(createMeeting(CODE, { customerName: 'Ravi', language: 'en' }))).toBe(
      'server',
    );
  });
});
