import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { loadMeeting } from '@/lib/session';
import { JoinPage } from '@/routes/JoinPage';

const CODE = 'd'.repeat(43);
const MEETING_ID = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';

const info = (over: object = {}) => ({
  product_name: 'TecBooks',
  product_slug: 'tecbooks',
  customer_name: 'Ravi Kumar',
  role: 'accountant',
  language: 'en',
  needs_role: false,
  expires_at: '2026-12-20T00:00:00Z',
  ...over,
});

type Answer = { status: number; body?: unknown } | 'network-error';

/** A fake API: answers by URL. Records what was sent to /meetings. */
function fakeApi(answers: { lookup: Answer; meetings?: Answer }) {
  const meetingBodies: unknown[] = [];
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const answer = url.endsWith('/invites/lookup') ? answers.lookup : answers.meetings;
    if (url.endsWith('/meetings')) meetingBodies.push(JSON.parse(init?.body as string));
    if (!answer || answer === 'network-error') throw new TypeError('Failed to fetch');
    return new Response(JSON.stringify(answer.body ?? {}), { status: answer.status });
  });
  vi.stubGlobal('fetch', fetchMock);
  return { fetchMock, meetingBodies };
}

function renderJoin() {
  return render(
    <MemoryRouter initialEntries={[`/join/${CODE}`]}>
      <Routes>
        <Route path="/join/:code" element={<JoinPage />} />
        <Route path="/m/:meetingId" element={<p>Meeting room</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe('JoinPage', () => {
  it('shows a loading message, then a form prefilled from the invite', async () => {
    fakeApi({ lookup: { status: 200, body: info() } });
    renderJoin();
    expect(screen.getByRole('status')).toHaveTextContent('Opening your invite');
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent(
      'Hi Ravi. Maya will walk you through TecBooks.',
    );
    expect(screen.getByLabelText('Your name')).toHaveValue('Ravi Kumar');
    expect(screen.getByLabelText('Language')).toHaveValue('en');
  });

  it('has no email field', async () => {
    fakeApi({ lookup: { status: 200, body: info() } });
    renderJoin();
    await screen.findByLabelText('Your name');
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
  });

  it('hides the role question when the company already chose a role', async () => {
    fakeApi({ lookup: { status: 200, body: info({ role: 'accountant', needs_role: false }) } });
    renderJoin();
    await screen.findByLabelText('Your name');
    expect(screen.queryByLabelText('Your role')).not.toBeInTheDocument();
  });

  it('asks for the role when the invite has none', async () => {
    fakeApi({ lookup: { status: 200, body: info({ role: null, needs_role: true }) } });
    renderJoin();
    expect(await screen.findByLabelText('Your role')).toBeInTheDocument();
  });

  it("lists the product's own roles, plus Not sure", async () => {
    const roles = [{ key: 'frontdesk', name: 'Front desk' }];
    fakeApi({ lookup: { status: 200, body: info({ role: null, needs_role: true, roles }) } });
    renderJoin();
    const select = await screen.findByLabelText('Your role');
    const options = Array.from(select.querySelectorAll('option')).map((o) => o.textContent);
    expect(options).toEqual(['Choose your role', 'Front desk', 'Not sure']);
  });

  it('shows what to fix, and sends nothing, when fields are empty', async () => {
    const { fetchMock } = fakeApi({
      lookup: { status: 200, body: info({ role: null, needs_role: true }) },
    });
    const user = userEvent.setup();
    renderJoin();
    await user.clear(await screen.findByLabelText('Your name'));
    await user.click(screen.getByRole('button', { name: 'Join meeting' }));

    expect(screen.getByText(/Enter your name/)).toBeInTheDocument();
    expect(screen.getByText(/Choose your role so Maya/)).toBeInTheDocument();
    expect(screen.getByText('Tick the box to continue.')).toBeInTheDocument();
    expect(screen.getByLabelText('Your name')).toHaveFocus(); // first problem gets focus
    expect(fetchMock).toHaveBeenCalledTimes(1); // only the lookup, never /meetings
  });

  it('joins: sends the choices, saves the pass for this tab, opens the room', async () => {
    const { meetingBodies } = fakeApi({
      lookup: { status: 200, body: info({ role: null, needs_role: true }) },
      meetings: {
        status: 201,
        body: { meeting_id: MEETING_ID, livekit_url: 'wss://x.livekit.cloud', token: 'tok' },
      },
    });
    const user = userEvent.setup();
    renderJoin();
    await screen.findByLabelText('Your name');
    await user.selectOptions(screen.getByLabelText('Language'), 'hi');
    await user.selectOptions(screen.getByLabelText('Your role'), 'sales');
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: 'Join meeting' }));

    expect(await screen.findByText('Meeting room')).toBeInTheDocument();
    expect(meetingBodies).toEqual([
      { invite_code: CODE, customer_name: 'Ravi Kumar', language: 'hi', role: 'sales' },
    ]);
    expect(loadMeeting(MEETING_ID)).toMatchObject({ token: 'tok', productName: 'TecBooks' });
  });

  it('says so when the invite link does not work', async () => {
    fakeApi({ lookup: { status: 404, body: { detail: 'Invite not found or expired' } } });
    renderJoin();
    expect(
      await screen.findByRole('heading', { name: 'This invite link does not work' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Join meeting' })).not.toBeInTheDocument();
  });

  it('lets the customer retry when the server cannot be reached', async () => {
    let up = false;
    const fetchMock = vi.fn(async () => {
      if (!up) throw new TypeError('Failed to fetch');
      return new Response(JSON.stringify(info()), { status: 200 });
    });
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    renderJoin();
    expect(await screen.findByRole('alert')).toHaveTextContent(/cannot reach Showpath/);
    up = true;
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByLabelText('Your name')).toBeInTheDocument();
  });

  it('shows a friendly retry message when starting the meeting fails (502)', async () => {
    fakeApi({
      lookup: { status: 200, body: info() },
      meetings: { status: 502, body: { detail: 'Could not start the meeting. Please try again.' } },
    });
    const user = userEvent.setup();
    renderJoin();
    await screen.findByLabelText('Your name');
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: 'Join meeting' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('could not start the meeting');
    // The form stays, with the button usable again
    await waitFor(() => expect(screen.getByRole('button', { name: 'Join meeting' })).toBeEnabled());
    expect(sessionStorage.length).toBe(0);
  });

  it('goes to the "link does not work" page if the invite expires while the form is open', async () => {
    fakeApi({
      lookup: { status: 200, body: info() },
      meetings: { status: 404, body: { detail: 'Invite not found or expired' } },
    });
    const user = userEvent.setup();
    renderJoin();
    await screen.findByLabelText('Your name');
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: 'Join meeting' }));
    expect(
      await screen.findByRole('heading', { name: 'This invite link does not work' }),
    ).toBeInTheDocument();
  });

  it('a booked meeting says when the link opens, and explains the 409', async () => {
    const opensAt = new Date(Date.now() + 3 * 3600_000).toISOString();
    fakeApi({
      lookup: { status: 200, body: info({ opens_at: opensAt }) },
      meetings: { status: 409, body: { detail: `This meeting link opens at ${opensAt}.` } },
    });
    const user = userEvent.setup();
    renderJoin();
    expect(await screen.findByText(/Your meeting is booked\. You can join from/)).toBeVisible();
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: 'Join meeting' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /This link opens at .+\. Please come back then\./,
    );
    expect(sessionStorage.length).toBe(0);
  });
});
