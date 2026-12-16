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
const step = {
  page_id: 'p1',
  target: { text: 'New booking', role: 'button' },
  narration: { en: 'Press it.' },
  optional: false,
};

/** A tiny in-memory API. */
async function fakeApi(page: Page) {
  const state = { products: [] as object[], docs: [] as object[], saved: null as unknown };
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
    if (path.endsWith('/documents')) return json(state.docs);
    if (path.endsWith('/pages')) return json([page1]);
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
      return json([{ id: 'w1', name: 'Create booking', description: '' }]);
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
