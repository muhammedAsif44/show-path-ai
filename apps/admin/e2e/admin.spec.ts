import { expect, test, type Page } from '@playwright/test';

const page1 = {
  id: 'p1',
  key: 'bookings',
  title: 'Bookings',
  url_pattern: '/bookings',
  headings: [],
  description: '',
  elements: [{ name: 'New booking', role: 'button', purpose: '' }],
  has_screenshot: false,
};
const draft = {
  id: 'dr1',
  kind: 'page',
  status: 'draft',
  note: '',
  has_screenshot: false,
  data: {
    title: 'Housekeeping',
    url_pattern: '/housekeeping',
    description: '',
    elements: [{ name: 'Mark as Clean', role: 'button', purpose: '' }],
  },
};
const step = {
  page_id: 'p1',
  target: { text: 'New booking', role: 'button' },
  narration: { en: 'Press it.' },
  optional: false,
};

/** A tiny in-memory API. */
async function fakeApi(page: Page) {
  const state = {
    products: [] as object[],
    docs: [] as object[],
    saved: null as unknown,
    drafts: [draft] as object[],
    plan: null as unknown,
    hours: null as unknown,
    joined: [] as string[],
    suggestions: [] as { id: string; question: string; answer: string; status: string }[],
    outdated: [
      {
        alert_id: 'a1',
        workflow_id: 'w1',
        workflow_name: 'Create a booking',
        step_number: 2,
        step_text: 'New Booking',
        reason: "Button 'New Booking' not found",
        times: 3,
        last_seen: '2026-12-20T05:00:00Z',
        page_id: null,
        page_title: 'Bookings',
        has_screenshot: false,
      },
    ] as object[],
    refreshed: 0,
  };
  await page.route('http://localhost:8000/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    const headers = {
      'access-control-allow-origin': 'http://localhost:5174',
      'access-control-allow-credentials': 'true',
      'access-control-allow-headers': 'content-type,x-requested-with',
      'access-control-allow-methods': 'GET,POST,PUT,PATCH,DELETE',
    };
    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, headers, json: body as object });
    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers });
    const me = { email: 'o@example.com', name: 'Owner', role: 'owner', company_name: 'Orvyn Labs' };
    if (path === '/auth/config') return json({ google_client_id: '' });
    if (path === '/auth/login' || path === '/auth/me') return json(me);
    if (path === '/products' && method === 'POST') {
      const product = { id: 'x1', has_logo: false, ...(request.postDataJSON() as object) };
      state.products.push(product);
      return json(product, 201);
    }
    if (path === '/products') return json(state.products);
    if (path.endsWith('/documents') && method === 'POST') {
      const doc = { id: 'd1', filename: 'guide.md', status: 'ready', error: null, size_bytes: 10 };
      state.docs.push(doc);
      return json(doc, 202);
    }
    if (path.endsWith('/questions') && !path.includes('/insights/') && method === 'GET')
      return json([]);
    if (path.endsWith('/evals') && method === 'GET')
      return json([
        { id: 'r1', status: 'done', passed: true, scores: [], failures: [], error: '' },
      ]);
    if (path.endsWith('/live') && method !== 'GET') {
      state.products = state.products.map((p) => ({ ...p, is_live: true }));
      return route.fulfill({ status: 204, headers });
    }
    if (path.endsWith('/documents')) return json(state.docs);
    if (path.endsWith('/pages') && !path.includes('/insights/')) return json([page1]);
    if (path.endsWith('/presenter')) return json({ arrow_color: '#FF6B4A' });
    if (path.endsWith('/workflows/w1') && method === 'PUT') {
      state.saved = request.postDataJSON();
      return json({ id: 'w1' });
    }
    if (path.endsWith('/workflows/w1'))
      return json({
        id: 'w1',
        name: 'Create booking',
        description: '',
        example_questions: [],
        steps: [step],
      });
    if (path.endsWith('/workflows'))
      return json([
        { id: 'w1', key: 'create_booking', name: 'Create booking', description: '' },
        { id: 'w2', key: 'check_in', name: 'Check a guest in', description: '' },
      ]);
    if (path.endsWith('/roles'))
      return json([{ id: 'r1', key: 'accountant', name: 'Accountant', items: 0 }]);
    if (path.endsWith('/roles/r1/plan/draft'))
      return json({ workflow_ids: ['w2', 'w1'], reasons: ['Guests arrive first.', 'Then book.'] });
    if (path.endsWith('/roles/r1/plan') && method === 'PUT') {
      state.plan = request.postDataJSON();
      return json([]);
    }
    if (path.endsWith('/roles/r1/plan')) return json([]);
    if (path.endsWith('/availability') && method === 'PUT') {
      state.hours = request.postDataJSON();
      return json({ ...(state.hours as object), book_url: 'http://meet.test/book/orvynpms' });
    }
    if (path.endsWith('/availability'))
      return json({
        timezone: 'Asia/Kolkata',
        slot_minutes: 30,
        weekly: {},
        book_url: 'http://meet.test/book/orvynpms',
      });
    if (path.endsWith('/bookings'))
      return json([
        {
          id: 'b1',
          name: 'Ravi Kumar',
          email: 'ravi@example.com',
          starts_at: '2026-12-18T05:00:00Z',
          status: 'confirmed',
        },
      ]);
    if (path.endsWith('/teach') && method === 'POST')
      return json({ join_url: 'http://meet.test/join/abc' }, 201);
    if (path.endsWith('/teach')) return json([]);
    if (path.endsWith('/drafts')) return json(state.drafts);
    if (path.endsWith('/drafts/dr1') && method === 'PUT') {
      state.drafts = [{ ...draft, status: 'accepted' }];
      return json(state.drafts[0]);
    }
    if (path.endsWith('/publish')) {
      state.drafts = [];
      return json({ pages: 1, workflows: 0, skipped: [] });
    }
    if (path.endsWith('/live'))
      return json([
        {
          id: 'm1',
          customer_name: 'Ravi Kumar',
          role: 'accountant',
          language: 'en',
          created_at: new Date().toISOString(),
          handoff: {
            id: 'h1',
            reason: 'sensitive_topic',
            reason_text: 'Billing, refund, cancellation or contract question',
            summary: 'Customer wants a refund for their subscription.',
            last_question: 'Can I get my money back?',
            page_key: 'invoices',
            status: 'requested',
            staff_name: null,
            alert_error: '',
            created_at: new Date().toISOString(),
          },
        },
      ]);
    if (path.endsWith('/meetings/m1/join') && method === 'POST') {
      state.joined.push('m1');
      return json({ join_url: 'about:blank#token=fake' });
    }
    if (path.endsWith('/meetings'))
      return json([
        {
          id: 'm1',
          customer_name: 'Ravi Kumar',
          role: 'accountant',
          language: 'en',
          status: 'ended',
          usage: null,
          created_at: '2026-12-17T05:00:00Z',
        },
      ]);
    if (path.endsWith('/meetings/m1/transcript'))
      return json({
        meeting_id: 'm1',
        customer_name: 'Ravi Kumar',
        retention_days: 90,
        lines: [
          {
            id: 'l1',
            speaker: 'customer',
            speaker_name: 'Ravi',
            text: 'How do I get a refund?',
            spoken_at: '2026-12-17T05:00:00Z',
          },
          {
            id: 'l2',
            speaker: 'presenter',
            speaker_name: 'Maya',
            text: "I'm not sure.",
            spoken_at: '2026-12-17T05:00:05Z',
          },
          {
            id: 'l3',
            speaker: 'staff',
            speaker_name: 'Anu',
            text: 'Open Billing and press Refund.',
            spoken_at: '2026-12-17T05:01:00Z',
          },
        ],
      });
    if (path.endsWith('/suggestions') && method === 'POST') {
      const body = request.postDataJSON() as { question: string; answer: string };
      const item = {
        id: 's1',
        meeting_id: 'm1',
        ...body,
        status: 'pending',
        created_at: '2026-12-17T05:02:00Z',
      };
      state.suggestions.push(item);
      return json(item, 201);
    }
    if (path.endsWith('/suggestions'))
      return json(
        state.suggestions.filter(
          (x) => x.status === (new URL(request.url()).searchParams.get('state') ?? 'pending'),
        ),
      );
    if (path.endsWith('/suggestions/s1/approve')) {
      state.suggestions = state.suggestions.map((x) => ({ ...x, status: 'approved' }));
      return json(state.suggestions[0]);
    }
    if (path.endsWith('/insights/overview'))
      return json({
        start: '2026-12-01',
        end: '2026-12-03',
        meetings: 5,
        finished_meetings: 4,
        avg_minutes: 22.5,
        tasks_finished: 7,
        practice_finished: 2,
        handoffs: 1,
        wrong_clicks: 3,
        rating_avg: 4.5,
        rating_count: 4,
        human_hours_per_onboarding: 2,
        hours_saved: 6.5,
        cost_total: null,
        cost_per_meeting: null,
        days: [
          { day: '2026-12-01', meetings: 1, questions: 2 },
          { day: '2026-12-02', meetings: 3, questions: 6 },
          { day: '2026-12-03', meetings: 1, questions: 1 },
        ],
      });
    if (path.endsWith('/insights/plans'))
      return json([
        { role: 'Accountant', customers: 2, tasks: 3, done: 3, taught: 1, percent_done: 50 },
      ]);
    if (path.endsWith('/insights/questions'))
      return json({
        last_refresh: '2026-12-03T21:30:00Z',
        topics: [
          {
            id: 'g1',
            name: 'Adding a new guest',
            count: 4,
            unanswered: 1,
            example: 'How do I add a guest?',
            weeks: [
              { week: '2026-11-30', count: 4 },
              { week: '2026-12-07', count: 0 },
            ],
          },
        ],
      });
    if (path.endsWith('/insights/refresh')) {
      state.refreshed += 1;
      return json({ queued: true }, 202);
    }
    if (path.endsWith('/insights/pages'))
      return json([
        {
          page_key: 'bookings',
          title: 'Bookings',
          page_id: 'p1',
          questions: 2,
          wrong_clicks: 3,
          hints: 1,
          score: 9,
        },
      ]);
    if (path.endsWith('/insights/gaps'))
      return json([
        {
          id: 'gap1',
          name: 'Exporting to Tally',
          count: 2,
          examples: ['How do I export to Tally?'],
          last_seen: '2026-12-03T05:00:00Z',
        },
      ]);
    if (path.endsWith('/insights/outdated')) return json(state.outdated);
    if (path.includes('/insights/outdated/') && path.endsWith('/resolve')) {
      state.outdated = [];
      return route.fulfill({ status: 204, headers });
    }
    return json({ detail: 'Not found' }, 404);
  });
  return state;
}

test('log in, create a product, upload a document, edit a task', async ({ page }) => {
  const state = await fakeApi(page);
  await page.goto('/login');
  await page.getByLabel('Email').fill('o@example.com');
  await page.getByLabel('Password').fill('correct horse battery');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await page.getByRole('button', { name: 'New product' }).click();
  await page.getByLabel('Name').fill('Orvyn PMS');
  await page.getByLabel('Slug').fill('orvynpms');
  await page.getByRole('button', { name: 'Save product' }).click();
  await page.getByRole('link', { name: 'Open' }).click();

  await expect(page.getByText('No documents yet')).toBeVisible();
  await page
    .getByLabel('Upload a help article')
    .setInputFiles({ name: 'guide.md', mimeType: 'text/markdown', buffer: Buffer.from('# x') });
  await expect(page.getByText('guide.md')).toBeVisible();

  await page.getByRole('link', { name: 'Workflows' }).click();
  await page.getByRole('button', { name: 'Open Create booking' }).click();
  await page.getByLabel('What the AI says (English)').fill('Press New booking.');
  await page.getByRole('button', { name: 'Save task' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible();
  expect(state.saved).toMatchObject({ steps: [{ narration: { en: 'Press New booking.' } }] });
});

test('start a teach session, accept a draft, publish', async ({ page }) => {
  const state = await fakeApi(page);
  state.products.push({
    id: 'x1',
    name: 'Orvyn PMS',
    slug: 'orvynpms',
    domains: [],
    has_logo: false,
  });
  await page.goto('/p/x1/teach');
  await page.getByRole('button', { name: 'Start teach session' }).click();
  await expect(page.getByLabel('Your teach link (shown only once)')).toHaveValue(
    'http://meet.test/join/abc',
  );
  await page.getByLabel('What "Mark as Clean" does').fill('Marks the room clean.');
  await page.getByRole('button', { name: 'Accept', exact: true }).click();
  await page.getByRole('button', { name: 'Publish 1 accepted' }).click();
  await expect(page.getByText('Published 1 pages and 0 tasks.')).toBeVisible();
  await expect(page.getByText('No drafts')).toBeVisible();
});

test('a passed test lets the manager go live', async ({ page }) => {
  const state = await fakeApi(page);
  state.products.push({
    id: 'x1',
    name: 'Orvyn PMS',
    slug: 'orvynpms',
    domains: [],
    has_logo: false,
    is_live: false,
  });
  await page.goto('/p/x1/test');
  await expect(page.getByText('Passed', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Go live' }).click();
  await expect(page.getByRole('button', { name: 'Take offline' })).toBeVisible();
});

test('build a learning plan with the AI draft', async ({ page }) => {
  const state = await fakeApi(page);
  state.products.push({
    id: 'x1',
    name: 'Orvyn PMS',
    slug: 'orvynpms',
    domains: [],
    has_logo: false,
  });
  await page.goto('/p/x1/plans');
  await expect(page.getByText('No tasks yet')).toBeVisible();
  await page.getByRole('button', { name: 'AI draft from knowledge' }).click();
  await expect(page.getByText('The AI suggested 2 tasks.')).toBeVisible();
  await expect(page.getByText('Guests arrive first.')).toBeVisible();
  await page.getByRole('button', { name: 'Save plan' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible();
  expect(state.plan).toEqual({ workflow_ids: ['w2', 'w1'] });
});

test('set weekly booking hours and see upcoming bookings', async ({ page }) => {
  const state = await fakeApi(page);
  state.products.push({
    id: 'x1',
    name: 'Orvyn PMS',
    slug: 'orvynpms',
    domains: [],
    has_logo: false,
  });
  await page.goto('/p/x1/booking');
  await expect(page.getByLabel('Booking page address')).toHaveValue(
    'http://meet.test/book/orvynpms',
  );
  await expect(page.getByText('Closed. Add weekly hours below')).toBeVisible();
  // The upcoming booking, shown in the company time zone (05:00 UTC is 10:30 in India).
  await expect(page.getByRole('cell', { name: 'Ravi Kumar' })).toBeVisible();
  await expect(page.getByRole('cell', { name: /10:30/ })).toBeVisible();

  // A wrong range is caught before saving.
  await page.getByRole('button', { name: 'Add hours on Monday' }).click();
  await page.getByLabel('Monday to').fill('09:00');
  await page.getByRole('button', { name: 'Save hours' }).click();
  await expect(page.getByText('Monday: the start must be before the end.')).toBeVisible();
  expect(state.hours).toBeNull();

  await page.getByLabel('Monday to').fill('13:00');
  await page.getByRole('button', { name: 'Add hours on Tuesday' }).click();
  await page.getByLabel('Meeting length').selectOption('45');
  await page.getByRole('button', { name: 'Save hours' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible();
  expect(state.hours).toEqual({
    timezone: 'Asia/Kolkata',
    slot_minutes: 45,
    weekly: { mon: [['10:00', '13:00']], tue: [['10:00', '17:00']] },
  });
  await expect(page.getByText('Customers can pick a free time here.')).toBeVisible();
});

test('see a meeting that needs a person, join it, and teach the AI the answer', async ({
  page,
}) => {
  const state = await fakeApi(page);
  state.products.push({
    id: 'x1',
    name: 'Orvyn PMS',
    slug: 'orvynpms',
    domains: [],
    has_logo: false,
  });
  await page.goto('/p/x1/live');
  await expect(page.getByRole('heading', { name: 'Ravi Kumar' })).toBeVisible();
  await expect(page.getByText('Needs a person')).toBeVisible();
  await expect(page.getByText('Customer wants a refund for their subscription.')).toBeVisible();
  const popup = page.waitForEvent('popup');
  await page.getByRole('button', { name: 'Join the meeting with Ravi Kumar' }).click();
  await popup;
  await expect.poll(() => state.joined).toEqual(['m1']);

  await page.goto('/p/x1/meetings');
  await page.getByRole('button', { name: 'Show transcript' }).click();
  await expect(page.getByText('Open Billing and press Refund.')).toBeVisible();
  await page.getByRole('button', { name: 'Add to knowledge' }).click();
  await expect(page.getByLabel('Customer question')).toHaveValue('How do I get a refund?');
  await expect(page.getByLabel('Answer for the AI to learn')).toHaveValue(
    'Open Billing and press Refund.',
  );
  await page.getByRole('button', { name: 'Send for review' }).click();
  await expect(page.getByText('Sent for review.')).toBeVisible();

  await page.goto('/p/x1/suggestions');
  await expect(page.getByLabel('Answer the AI will learn')).toHaveValue(
    'Open Billing and press Refund.',
  );
  await page.getByRole('button', { name: 'Approve: add to knowledge' }).click();
  await expect(page.getByText('Nothing here')).toBeVisible();
  expect(state.suggestions[0]?.status).toBe('approved');
});

test('Insights: see numbers, top questions, confusing pages, gaps and fix an outdated step', async ({
  page,
}) => {
  const state = await fakeApi(page);
  state.products.push({
    id: 'x1',
    name: 'Orvyn PMS',
    slug: 'orvynpms',
    domains: [],
    has_logo: false,
  });
  await page.goto('/p/x1/insights');
  await expect(page.getByRole('heading', { name: 'Insights' })).toBeVisible();
  await expect(page.getByText('6.5')).toBeVisible(); // human hours saved
  await expect(page.getByText('4.5 / 5')).toBeVisible();
  await expect(page.getByText('Not set')).toBeVisible(); // prices not set: cost unknown
  await expect(page.getByText('Accountant')).toBeVisible();
  await expect(page.getByRole('img', { name: 'Meetings and questions per day' })).toBeVisible();

  await page.getByRole('button', { name: 'Top questions' }).click();
  await expect(page.getByText('Adding a new guest (4)')).toBeVisible();
  await expect(page.getByText('1 not answered by the AI')).toBeVisible();
  await page.getByRole('button', { name: 'Group questions now' }).click();
  await expect.poll(() => state.refreshed).toBe(1);

  await page.getByRole('button', { name: 'Confusing pages' }).click();
  await expect(page.getByText('3 wrong clicks')).toBeVisible();

  await page.getByRole('button', { name: 'Knowledge gaps' }).click();
  await expect(page.getByText('How do I export to Tally?')).toBeVisible();

  await page.getByRole('button', { name: 'Outdated steps' }).click();
  await expect(page.getByText('Create a booking, step 2')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Fix this workflow' })).toHaveAttribute(
    'href',
    '/p/x1/workflows?workflow=w1',
  );
  await page.getByRole('button', { name: 'Mark as fixed' }).click();
  await expect(page.getByText('No outdated steps')).toBeVisible();

  await page.getByRole('button', { name: 'Overview' }).click();
  await page.getByLabel('From').fill('2026-12-05');
  await page.getByLabel('To').fill('2026-12-01');
  await expect(page.getByText('The start day must not be after the end day.')).toBeVisible();
});
