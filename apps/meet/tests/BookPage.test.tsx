import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { BookPage } from '@/routes/BookPage';

const BOOKING_ID = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';
const page = (over: object = {}) => ({
  product_name: 'Orvyn PMS',
  timezone: 'Asia/Kolkata',
  slot_minutes: 30,
  slots: ['2026-12-18T05:00:00Z', '2026-12-18T05:30:00Z', '2026-12-19T05:00:00Z'],
  ...over,
});

type Answer = { status: number; body?: unknown };

/** A fake API that answers by the end of the URL and records what was posted. */
function fakeApi(answers: { page: Answer; start?: Answer; verify?: Answer }) {
  const posted: Record<string, unknown> = {};
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const key = url.endsWith('/start') ? 'start' : url.endsWith('/verify') ? 'verify' : 'page';
    if (init?.body) posted[key] = JSON.parse(init.body as string);
    const answer = answers[key] ?? { status: 500 };
    return new Response(JSON.stringify(answer.body ?? {}), { status: answer.status });
  });
  vi.stubGlobal('fetch', fetchMock);
  return posted;
}

function renderBook() {
  return render(
    <MemoryRouter initialEntries={['/book/orvynpms']}>
      <Routes>
        <Route path="/book/:slug" element={<BookPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe('BookPage', () => {
  it('books a time: pick, details, code, done', async () => {
    const posted = fakeApi({
      page: { status: 200, body: page() },
      start: { status: 201, body: { booking_id: BOOKING_ID } },
      verify: {
        status: 200,
        body: {
          starts_at: '2026-12-18T05:00:00Z',
          ends_at: '2026-12-18T05:30:00Z',
          join_url: 'http://localhost:5173/join/abc',
        },
      },
    });
    const user = userEvent.setup();
    renderBook();

    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent(
      'Book your Orvyn PMS walkthrough',
    );
    const times = screen.getAllByRole('button', { name: /^Book / });
    expect(times.length).toBeGreaterThan(0);
    await user.click(times[0]!);

    // Empty form: errors, nothing sent.
    await user.click(screen.getByRole('button', { name: 'Send me a code' }));
    expect(screen.getByText('Enter your name.')).toBeInTheDocument();
    expect(posted.start).toBeUndefined();

    await user.type(screen.getByLabelText('Your name'), 'Ravi Kumar');
    await user.type(screen.getByLabelText('Work email'), 'ravi@example.com');
    await user.click(screen.getByRole('button', { name: 'Send me a code' }));

    expect(await screen.findByRole('heading', { name: 'Check your email' })).toBeInTheDocument();
    expect(posted.start).toMatchObject({ name: 'Ravi Kumar', email: 'ravi@example.com' });

    await user.type(screen.getByLabelText('Code'), '123 456');
    await user.click(screen.getByRole('button', { name: 'Confirm booking' }));

    expect(await screen.findByRole('heading', { name: 'You are booked' })).toBeInTheDocument();
    expect(posted.verify).toEqual({ booking_id: BOOKING_ID, code: '123456' });
  });

  it('shows the server message when the code is wrong', async () => {
    fakeApi({
      page: { status: 200, body: page() },
      start: { status: 201, body: { booking_id: BOOKING_ID } },
      verify: {
        status: 409,
        body: { detail: 'That code is not right. Check the email and try again.' },
      },
    });
    const user = userEvent.setup();
    renderBook();
    await user.click((await screen.findAllByRole('button', { name: /^Book / }))[0]!);
    await user.type(screen.getByLabelText('Your name'), 'Ravi');
    await user.type(screen.getByLabelText('Work email'), 'ravi@example.com');
    await user.click(screen.getByRole('button', { name: 'Send me a code' }));
    await user.type(await screen.findByLabelText('Code'), '000000');
    await user.click(screen.getByRole('button', { name: 'Confirm booking' }));
    expect(
      await screen.findByText('That code is not right. Check the email and try again.'),
    ).toBeInTheDocument();
  });

  it('says booking is not open when the page is off', async () => {
    fakeApi({ page: { status: 404, body: { detail: 'Booking page not found' } } });
    renderBook();
    expect(await screen.findByRole('heading', { name: 'Booking is not open' })).toBeInTheDocument();
  });

  it('says so when every time is taken', async () => {
    fakeApi({ page: { status: 200, body: page({ slots: [] }) } });
    renderBook();
    expect(
      await screen.findByRole('heading', { name: 'No free times right now' }),
    ).toBeInTheDocument();
  });
});
