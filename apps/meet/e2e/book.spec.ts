import { expect, test } from '@playwright/test';

/** Match only calls to the API, not the page itself (which has the same path on :5173). */
const api = (path: string) => (url: URL) => url.port !== '5173' && url.pathname === path;

const BOOKING_ID = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';

/** Free times tomorrow and the day after, at whole hours (UTC). */
function slots(): string[] {
  const day = new Date();
  day.setUTCHours(5, 0, 0, 0);
  const out: string[] = [];
  for (const add of [1, 2]) {
    for (const hour of [5, 6]) {
      const t = new Date(day.getTime() + add * 86_400_000);
      t.setUTCHours(hour);
      out.push(t.toISOString());
    }
  }
  return out;
}

test('a customer books a time with an email code', async ({ page }) => {
  const free = slots();
  const posted: Record<string, unknown> = {};

  // Fake the Showpath API, so the test needs no backend.
  await page.route(api('/book/orvynpms'), (route) =>
    route.fulfill({
      json: { product_name: 'Orvyn PMS', timezone: 'Asia/Kolkata', slot_minutes: 30, slots: free },
    }),
  );
  await page.route(api('/book/orvynpms/start'), (route) => {
    posted.start = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: { booking_id: BOOKING_ID } });
  });
  await page.route(api('/book/orvynpms/verify'), (route) => {
    posted.verify = route.request().postDataJSON();
    const body = posted.verify as { code: string };
    if (body.code !== '246810')
      return route.fulfill({
        status: 409,
        json: { detail: 'That code is not right. Check the email and try again.' },
      });
    return route.fulfill({
      json: {
        starts_at: free[0],
        ends_at: free[0],
        join_url: 'http://localhost:5173/join/abc',
      },
    });
  });

  await page.goto('/book/orvynpms');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    'Book your Orvyn PMS walkthrough',
  );

  await page
    .getByRole('button', { name: /^Book / })
    .first()
    .click();
  await page.getByLabel('Your name').fill('Ravi Kumar');
  await page.getByLabel('Work email').fill('ravi@example.com');
  await page.getByRole('button', { name: 'Send me a code' }).click();

  await expect(page.getByRole('heading', { name: 'Check your email' })).toBeFocused();
  expect(posted.start).toMatchObject({
    name: 'Ravi Kumar',
    email: 'ravi@example.com',
    starts_at: free[0],
  });

  // A wrong code shows the server's message and stays on the code step.
  await page.getByLabel('Code').fill('111111');
  await page.getByRole('button', { name: 'Confirm booking' }).click();
  await expect(
    page.getByText('That code is not right. Check the email and try again.'),
  ).toBeVisible();

  await page.getByLabel('Code').fill('246810');
  await page.getByRole('button', { name: 'Confirm booking' }).click();
  await expect(page.getByRole('heading', { name: 'You are booked' })).toBeVisible();
  expect(posted.verify).toEqual({ booking_id: BOOKING_ID, code: '246810' });
});

test('the booking page works on a phone-sized screen', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await page.route(api('/book/orvynpms'), (route) =>
    route.fulfill({
      json: {
        product_name: 'Orvyn PMS',
        timezone: 'Asia/Kolkata',
        slot_minutes: 30,
        slots: slots(),
      },
    }),
  );
  await page.goto('/book/orvynpms');
  await expect(page.getByRole('button', { name: /^Book / }).first()).toBeVisible();
  // No sideways scrolling.
  const wide = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(wide).toBe(false);
});
