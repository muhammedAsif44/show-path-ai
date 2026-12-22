import { expect, test, type Page } from '@playwright/test';

const MEETING_ID = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';
const STORED = {
  meetingId: MEETING_ID,
  livekitUrl: 'ws://127.0.0.1:1', // nothing listens here, on purpose
  token: 'not-a-real-token',
  customerName: 'Ravi Kumar',
  productName: 'TecBooks',
};

/** Pretend the join page already saved a pass for this tab. */
async function withSavedPass(page: Page) {
  await page.addInitScript((stored) => {
    sessionStorage.setItem('showpath.meeting', JSON.stringify(stored));
  }, STORED);
}

/** Make the LiveKit connection hang (never answer), so the room screen stays open for the test. */
async function hangLiveKit(page: Page) {
  await page.routeWebSocket(/127\.0\.0\.1:1/, () => {
    /* never reply */
  });
}

test('a room without a saved pass tells the customer to open the invite link again', async ({
  page,
}) => {
  await page.goto(`/m/${MEETING_ID}`);
  await expect(page.getByRole('heading', { name: 'Open your invite link again' })).toBeVisible();
});

test('the real room screen (with LiveKit hooks) renders while connecting, without errors', async ({
  page,
}) => {
  const crashes: string[] = [];
  page.on('pageerror', (error) => crashes.push(error.message));
  await withSavedPass(page);
  await hangLiveKit(page);

  await page.goto(`/m/${MEETING_ID}`);

  await expect(page.getByText('TecBooks onboarding')).toBeVisible();
  await expect(page.getByTestId('reconnect-banner')).toHaveText(/Connecting/);
  await expect(page.getByTestId('status-chip')).toHaveText('Maya is joining');
  await expect(page.getByRole('button', { name: /Microphone/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Camera/ })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Share screen' })).toBeVisible();
  await expect(page.getByRole('tab', { name: /Chat/ })).toBeVisible();
  await expect(page.getByTestId('captions')).toContainText('Captions appear here');

  await page.waitForTimeout(1500);
  expect(crashes).toEqual([]);
});

test('Leave goes to "You left the meeting" and forgets the pass', async ({ page }) => {
  await withSavedPass(page);
  await hangLiveKit(page);
  await page.goto(`/m/${MEETING_ID}`);
  await page.getByRole('button', { name: 'Leave' }).click();
  // Leave first asks "How was your meeting?". Rating is optional: Skip leaves at once.
  await expect(page.getByRole('dialog', { name: 'How was your meeting?' })).toBeVisible();
  await page.getByRole('button', { name: 'Skip' }).click();
  await expect(page.getByRole('heading', { name: 'You left the meeting' })).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem('showpath.meeting'))).toBeNull();
});

test('if the server cannot be reached, the customer can try to rejoin and keeps the pass', async ({
  page,
}) => {
  await withSavedPass(page); // LiveKit is NOT faked here: the address is dead
  await page.goto(`/m/${MEETING_ID}`);
  await expect(page.getByRole('heading', { name: 'We lost the connection' })).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem('showpath.meeting'))).not.toBeNull();
  await page.getByRole('button', { name: 'Rejoin meeting' }).click();
  await expect(page).toHaveURL(new RegExp(`/(m/${MEETING_ID}|left)$`)); // it tried again
});
