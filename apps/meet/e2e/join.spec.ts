import { expect, test, type Page } from '@playwright/test';

const CODE = 'e'.repeat(43);
const invite = (over: object = {}) => ({
  product_name: 'TecBooks',
  product_slug: 'tecbooks',
  customer_name: 'Ravi Kumar',
  role: null,
  language: null,
  needs_role: true,
  expires_at: '2026-12-20T00:00:00Z',
  ...over,
});

/** Fake the Showpath API for this page, so the test needs no backend. Returns what was posted to /meetings. */
async function fakeApi(page: Page, lookup: { status: number; body: object }, meetingStatus = 502) {
  const posted: unknown[] = [];
  await page.route('**/invites/lookup', (route) =>
    route.fulfill({ status: lookup.status, json: lookup.body }),
  );
  await page.route('**/meetings', (route) => {
    posted.push(route.request().postDataJSON());
    return route.fulfill({
      status: meetingStatus,
      json: { detail: 'Could not start the meeting. Please try again.' },
    });
  });
  return posted;
}

test('the join page loads and checks empty fields', async ({ page }) => {
  const posted = await fakeApi(page, { status: 200, body: invite() });
  await page.goto(`/join/${CODE}`);

  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    /Hi Ravi\. Maya will walk you through TecBooks\./,
  );
  await expect(page.getByLabel('Your name')).toHaveValue('Ravi Kumar');

  // Empty the name and press Join without choosing a role or ticking the box.
  await page.getByLabel('Your name').fill('');
  await page.getByRole('button', { name: 'Join meeting' }).click();

  await expect(page.getByText('Enter your name so Maya knows what to call you.')).toBeVisible();
  await expect(
    page.getByText('Choose your role so Maya can show you the right things.'),
  ).toBeVisible();
  await expect(page.getByText('Tick the box to continue.')).toBeVisible();
  await expect(page.getByLabel('Your name')).toBeFocused();
  expect(posted).toEqual([]); // nothing was sent to the API
  await expect(page).toHaveURL(new RegExp(`/join/${CODE}$`));
});

test('joining sends the choices and, if the server fails, stays on the form with a clear message', async ({
  page,
}) => {
  const posted = await fakeApi(page, { status: 200, body: invite() }, 502);
  await page.goto(`/join/${CODE}`);

  await page.getByLabel('Language').selectOption('ml');
  await page.getByLabel('Your role').selectOption('accountant');
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Join meeting' }).click();

  await expect(page.getByRole('alert')).toContainText('could not start the meeting');
  expect(posted).toEqual([
    { invite_code: CODE, customer_name: 'Ravi Kumar', language: 'ml', role: 'accountant' },
  ]);
  await expect(page.getByRole('button', { name: 'Join meeting' })).toBeEnabled();
});

test('an invite link that does not work says so', async ({ page }) => {
  await fakeApi(page, { status: 404, body: { detail: 'Invite not found or expired' } });
  await page.goto(`/join/${CODE}`);
  await expect(page.getByRole('heading', { name: 'This invite link does not work' })).toBeVisible();
});

test('the form can be used with the keyboard only', async ({ page }) => {
  await fakeApi(page, { status: 200, body: invite({ role: 'accountant', needs_role: false }) });
  await page.goto(`/join/${CODE}`);
  await page.getByLabel('Your name').focus();
  await page.keyboard.press('Tab'); // language
  await expect(page.getByLabel('Language')).toBeFocused();
  await page.keyboard.press('Tab'); // consent checkbox
  await expect(page.getByRole('checkbox')).toBeFocused();
  await page.keyboard.press('Space');
  await expect(page.getByRole('checkbox')).toBeChecked();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Join meeting' })).toBeFocused();
});

test('the preview room shows the meeting screen (development page)', async ({ page }) => {
  await page.goto('/dev/room');
  await expect(page.getByTestId('status-chip')).toBeVisible();
  await page.getByRole('button', { name: 'waiting_click', exact: true }).click();
  await expect(page.getByTestId('status-chip')).toHaveText('Waiting for your click');
  await page.getByRole('tab', { name: /Plan/ }).click();
  await expect(page.getByText('Create an invoice')).toBeVisible();
});
