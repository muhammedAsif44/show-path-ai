import { chromium, expect, test, type BrowserContext, type Page } from '@playwright/test';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const EXTENSION = resolve(import.meta.dirname, '../dist-test');
const APP = 'http://localhost:5180';
const MEET = 'http://localhost:5173/__fake-meet'; // matches externally_connectable; the page is faked below
const MEETING_ID = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';

// The "meeting page" is a tiny fake. It uses the real chrome.runtime.connect that Chrome gives
// to pages listed in externally_connectable.
const FAKE_MEET_HTML = `<!doctype html><title>fake meet</title><script>
  window.__events = []; window.__states = [];
  window.connectHelper = (id) => {
    const port = chrome.runtime.connect(id);
    port.onMessage.addListener((m) => (m.kind === 'state' ? window.__states : window.__events).push(m));
    window.__port = port;
  };
  window.sendToHelper = (m) => window.__port.postMessage(m);
</script>`;

let context: BrowserContext;
let extensionId = '';
let meet: Page;

type Msg = { kind: string; state?: Record<string, boolean>; message?: Record<string, unknown> };
const events = (page: Page) => page.evaluate(() => (window as unknown as { __events: Msg[] }).__events);
const lastState = (page: Page) =>
  page.evaluate(() => (window as unknown as { __states: Msg[] }).__states.at(-1)?.state ?? null);
const send = (page: Page, message: object) =>
  page.evaluate((m) => (window as unknown as { sendToHelper: (m: object) => void }).sendToHelper(m), message);

function arrowShow(target: object, label = 'Click here', stepId = 'step-1') {
  return {
    kind: 'arrow',
    message: { v: 1, id: crypto.randomUUID(), ts: Date.now(), type: 'arrow.show', step_id: stepId, label, mode: 'dom', target },
  };
}
const arrowClear = (stepId?: string) => ({
  kind: 'arrow',
  message: { v: 1, id: crypto.randomUUID(), ts: Date.now(), type: 'arrow.clear', ...(stepId ? { step_id: stepId } : {}) },
});

/** Outline and arrow positions of the overlay, or null if there is no overlay. */
async function overlayBoxes(page: Page) {
  return page.evaluate(() => {
    const host = document.querySelector('showpath-helper-overlay');
    const root = host?.shadowRoot;
    const outline = root?.querySelector('.outline') as HTMLElement | null;
    const label = root?.querySelector('.label') as HTMLElement | null;
    if (!outline || !label) return null;
    const o = outline.getBoundingClientRect();
    return { outline: { x: o.x, y: o.y, w: o.width, h: o.height }, label: label.textContent };
  });
}

test.beforeAll(async () => {
  context = await chromium.launchPersistentContext(mkdtempSync(join(tmpdir(), 'showpath-helper-')), {
    channel: 'chromium', // the full Chromium build (supports extensions, also without a window)
    viewport: { width: 1280, height: 800 },
    args: [`--disable-extensions-except=${EXTENSION}`, `--load-extension=${EXTENSION}`],
  });
  const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent('serviceworker'));
  extensionId = new URL(worker.url()).host;

  meet = await context.newPage();
  await meet.route(`${MEET}*`, (route) => route.fulfill({ contentType: 'text/html', body: FAKE_MEET_HTML }));
  await meet.goto(MEET);
  await meet.evaluate((id) => (window as unknown as { connectHelper: (id: string) => void }).connectHelper(id), extensionId);
});

test.afterAll(async () => {
  await context.close();
});

test.describe.serial('Showpath Helper on the fake accounting app', () => {
  let app: Page;

  test('hello starts the meeting; the Helper reports permission and the product tab', async () => {
    await send(meet, { kind: 'hello', meeting_id: MEETING_ID, product_domain: 'localhost:5180' });
    await expect.poll(() => lastState(meet)).toMatchObject({ active: true, permitted: true, product_tab_found: false });

    app = await context.newPage();
    await app.goto(`${APP}/sales`);
    await app.bringToFront();
    await expect.poll(() => lastState(meet), { timeout: 10_000 }).toMatchObject({ product_tab_found: true });
  });

  test('sends a page.snapshot with the visible clickable elements (max 80, icon-only buttons named)', async () => {
    // The iframe's button arrives in a later snapshot, so wait until it is in the merged list.
    await expect
      .poll(
        async () =>
          (await events(meet)).some(
            (e) =>
              e.message?.type === 'page.snapshot' &&
              (e.message.elements as { text: string }[]).some((el) => el.text === 'Contact support'),
          ),
        { timeout: 10_000 },
      )
      .toBe(true);
    const snapshot = (await events(meet)).filter((e) => e.message?.type === 'page.snapshot').at(-1)!.message as {
      url: string;
      elements: { id: string; text: string; role: string; aria_label?: string; box: number[] }[];
    };
    expect(snapshot.url).toBe(`${APP}/sales`);
    expect(snapshot.elements.length).toBeLessThanOrEqual(80);
    const texts = snapshot.elements.map((e) => e.text);
    expect(texts).toEqual(expect.arrayContaining(['Dashboard', 'Sales', 'Reports', '+ New', 'Actions ▾', 'Shadow action', 'Contact support']));
    expect(snapshot.elements.find((e) => e.aria_label === 'Settings')).toBeTruthy(); // icon-only, aria-label
    expect(snapshot.elements.find((e) => e.aria_label === 'Help center')).toBeTruthy(); // icon-only, title
    for (const e of snapshot.elements) {
      expect(e.box).toHaveLength(4);
      for (const n of e.box) {
        expect(n).toBeGreaterThanOrEqual(0);
        expect(n).toBeLessThanOrEqual(1);
      }
    }
    // The button far below the fold is not visible, so it is not in the snapshot.
    expect(texts).not.toContain('Archive old invoices');
  });

  test('arrow.show draws a coral outline on "+ New" inside a Shadow DOM, and arrow.clear removes it', async () => {
    await send(meet, arrowShow({ text: '+ New', role: 'button' }, 'Click here'));
    await expect.poll(() => overlayBoxes(app)).not.toBeNull();
    const button = (await app.locator('#new').boundingBox())!;
    const boxes = (await overlayBoxes(app))!;
    expect(boxes.label).toBe('Click here');
    // The outline surrounds the button (4 px margin each side).
    expect(Math.abs(boxes.outline.x - (button.x - 4))).toBeLessThan(3);
    expect(Math.abs(boxes.outline.y - (button.y - 4))).toBeLessThan(3);
    expect(Math.abs(boxes.outline.w - (button.width + 8))).toBeLessThan(3);
    // The page itself is untouched: the overlay lives in its own shadow root.
    expect(await app.locator('showpath-helper-overlay').count()).toBe(1);

    await send(meet, arrowClear('step-1'));
    await expect.poll(() => app.locator('showpath-helper-overlay').count()).toBe(0);
  });

  test('an arrow for an off-screen button scrolls it into view; an icon-only button is found by its label', async () => {
    expect(await app.evaluate(() => scrollY)).toBe(0);
    await send(meet, arrowShow({ text: 'Archive old invoices' }, 'Archive here', 'step-2'));
    await expect.poll(() => overlayBoxes(app), { timeout: 8_000 }).not.toBeNull();
    await expect.poll(() => app.evaluate(() => scrollY)).toBeGreaterThan(500);
    await expect(app.locator('#archive')).toBeInViewport();
    await send(meet, arrowClear());

    await send(meet, arrowShow({ aria_label: 'Settings' }, 'Settings', 'step-3'));
    await expect.poll(() => overlayBoxes(app)).not.toBeNull();
    await send(meet, arrowClear());
  });

  test('the arrow follows the element when the page scrolls', async () => {
    await app.evaluate(() => scrollTo(0, 0));
    await send(meet, arrowShow({ text: '+ New' }, 'Click here', 'step-4'));
    await expect.poll(() => overlayBoxes(app)).not.toBeNull();
    const before = (await overlayBoxes(app))!.outline;
    await app.evaluate(() => scrollTo(0, 40));
    await expect.poll(async () => (await overlayBoxes(app))!.outline.y).toBeLessThan(before.y - 30);
    await send(meet, arrowClear());
    await app.evaluate(() => scrollTo(0, 0));
  });

  test('an arrow can point inside an open shadow DOM and inside an iframe', async () => {
    await send(meet, arrowShow({ text: 'Shadow action' }, 'Shadow', 'step-5'));
    await expect.poll(() => overlayBoxes(app)).not.toBeNull();
    await send(meet, arrowClear());
    await expect.poll(() => app.locator('showpath-helper-overlay').count()).toBe(0);

    await send(meet, arrowShow({ text: 'Contact support' }, 'Help', 'step-6'));
    const frame = app.frames().find((f) => f.url().endsWith('/frame.html'))!;
    await expect.poll(() => frame.locator('showpath-helper-overlay').count()).toBe(1);
    await send(meet, arrowClear());
  });

  test('reports clicks and single-page-app navigation (page.changed)', async () => {
    await app.locator('#new').click();
    await expect
      .poll(async () => (await events(meet)).some((e) => e.message?.type === 'click' && (e.message.element as { text: string }).text === '+ New'))
      .toBe(true);

    await app.getByRole('link', { name: 'Reports' }).click();
    await expect
      .poll(async () => (await events(meet)).filter((e) => e.message?.type === 'page.changed').at(-1)?.message?.url)
      .toBe(`${APP}/reports`);
    // A fresh snapshot follows the change.
    await expect
      .poll(async () => (await events(meet)).filter((e) => e.message?.type === 'page.snapshot').at(-1)?.message?.url)
      .toBe(`${APP}/reports`);
    await app.getByRole('link', { name: 'Sales' }).click();
  });

  test('PRIVACY: what the user types never appears in any message', async () => {
    const secrets = ['SECRET-customer-123', 'SECRET-amount-456', 'SECRET-notes-789', 'SECRET-password-000'];
    await app.locator('#customer').fill(secrets[0]!);
    await app.locator('#amount').fill(secrets[1]!);
    await app.locator('#notes').fill(secrets[2]!);
    await app.locator('#password').fill(secrets[3]!);
    await app.locator('#save').click(); // clicking a button makes the Helper send a fresh snapshot
    await app.locator('#customer').click(); // reported by its label only
    await app.getByRole('link', { name: 'Dashboard' }).click();
    await app.getByRole('link', { name: 'Sales' }).click();
    await app.waitForTimeout(1500); // let the debounce (500 ms) send the newest snapshot

    const all = JSON.stringify(await events(meet));
    for (const secret of secrets) expect(all).not.toContain(secret);
    expect(all).not.toContain('SECRET');
    // Fields are listed by their label only (so the guide can point at them), with no text.
    const lastSnap = (await events(meet)).filter((e) => e.message?.type === 'page.snapshot').at(-1)!.message as {
      elements: { role: string; text: string }[];
    };
    expect(lastSnap.elements.filter((e) => e.role === 'textbox').every((e) => e.text === '')).toBe(true);
  });

  test('ending the meeting removes the arrow and stops reporting', async () => {
    await send(meet, arrowShow({ text: '+ New' }, 'Click here', 'step-7'));
    await expect.poll(() => overlayBoxes(app)).not.toBeNull();
    await send(meet, { kind: 'end' });
    await expect.poll(() => app.locator('showpath-helper-overlay').count()).toBe(0);
    await expect.poll(() => lastState(meet)).toMatchObject({ active: false });

    const count = (await events(meet)).length;
    await app.locator('#new').click();
    await app.waitForTimeout(1000);
    expect((await events(meet)).length).toBe(count);
  });

  test('an invalid hello (all websites) is ignored', async () => {
    await send(meet, { kind: 'hello', meeting_id: MEETING_ID, product_domain: '*' });
    await send(meet, { kind: 'ping' });
    await expect.poll(() => lastState(meet)).toMatchObject({ active: false });
  });
});

test('a page that is not listed in externally_connectable cannot connect', async () => {
  const other = await context.newPage();
  await other.route('http://localhost:5999/**', (route) => route.fulfill({ contentType: 'text/html', body: FAKE_MEET_HTML }));
  await other.goto('http://localhost:5999/x');
  // chrome.runtime.connect is not even offered to this page.
  expect(await other.evaluate(() => typeof (window as unknown as { chrome?: { runtime?: { connect?: unknown } } }).chrome?.runtime?.connect)).toBe('undefined');
  await other.close();
});
