import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { collect, clickableFromPath, describeClicked, findTarget, matchScore, MAX_ELEMENTS } from '../src/content/collect';
import { mergeSnapshots, MAX_SNAPSHOT_BYTES } from '../src/background/merge';
import { envelope, PageSnapshotMessageSchema } from '@showpath/protocol';

const OFFSET = { x: 0, y: 0, width: 1000, height: 800 };

// jsdom has no layout, so every element gets a fake box, stacked in a column.
let nextTop = 0;
beforeEach(() => {
  nextTop = 0;
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function () {
    const top = (nextTop += 10) % 700;
    return { left: 10, top, right: 110, bottom: top + 30, width: 100, height: 30, x: 10, y: top, toJSON() {} } as DOMRect;
  });
  Object.defineProperty(window, 'innerWidth', { value: 1000, configurable: true });
  Object.defineProperty(window, 'innerHeight', { value: 800, configurable: true });
  // jsdom has no innerText: use textContent.
  Object.defineProperty(HTMLElement.prototype, 'innerText', { get() { return this.textContent; }, configurable: true });
});
afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = '';
});

describe('collect', () => {
  it('finds buttons, links and menu items with text, role and accessible name', () => {
    document.body.innerHTML = `
      <a href="/sales">Sales</a>
      <button>+ New</button>
      <button aria-label="Settings"><svg></svg></button>
      <button title="Help center"></button>
      <div role="menuitem">Export</div>
      <div>plain text</div>`;
    const found = collect({ offset: OFFSET });
    const byName = Object.fromEntries(found.map((f) => [f.data.text || f.data.aria_label, f.data]));
    expect(byName['Sales']?.role).toBe('link');
    expect(byName['+ New']?.role).toBe('button');
    expect(byName['Settings']?.aria_label).toBe('Settings');
    expect(byName['Help center']?.aria_label).toBe('Help center'); // title becomes the name
    expect(byName['Export']?.role).toBe('menuitem');
    expect(found).toHaveLength(5);
  });

  it('PRIVACY: never reads typed values, and skips text boxes completely', () => {
    document.body.innerHTML = `
      <input type="text" value="SECRET-a" />
      <textarea>SECRET-b</textarea>
      <select><option>SECRET-c</option></select>
      <div contenteditable="true">SECRET-d</div>
      <div role="textbox">SECRET-e</div>
      <button>Save <input type="text" value="SECRET-f" /></button>
      <button><span contenteditable="true">SECRET-g</span></button>
      <input type="submit" value="Send" />
      <input type="checkbox" value="SECRET-h" />`;
    const found = collect({ offset: OFFSET });
    expect(JSON.stringify(found.map((f) => f.data))).not.toContain('SECRET');
    expect(found.map((f) => f.data.text).sort()).toEqual(['', '', '', 'Send'].sort());
  });

  it('looks inside open shadow DOM', () => {
    const host = document.createElement('div');
    document.body.append(host);
    host.attachShadow({ mode: 'open' }).innerHTML = '<button>Inside shadow</button>';
    expect(collect({ offset: OFFSET }).map((f) => f.data.text)).toEqual(['Inside shadow']);
  });

  it('skips hidden, disabled and aria-hidden things', () => {
    document.body.innerHTML = `
      <button disabled>Disabled</button>
      <div aria-hidden="true"><button>Hidden by aria</button></div>
      <button>Ok</button>`;
    expect(collect({ offset: OFFSET }).map((f) => f.data.text)).toEqual(['Ok']);
  });

  it('never returns more than 80 elements', () => {
    document.body.innerHTML = Array.from({ length: 200 }, (_, i) => `<button>B${i}</button>`).join('');
    expect(collect({ offset: OFFSET })).toHaveLength(MAX_ELEMENTS);
  });

  it('gives stable ids that survive re-ordering, and different ids to identical buttons', () => {
    document.body.innerHTML = '<button>Alpha</button><button>View</button><button>View</button>';
    const first = collect({ offset: OFFSET }).map((f) => f.data.id);
    document.body.innerHTML = '<button>View</button><button>Alpha</button><button>View</button>';
    const second = collect({ offset: OFFSET }).map((f) => f.data.id);
    expect(new Set(first).size).toBe(3);
    expect([...first].sort()).toEqual([...second].sort());
  });

  it('boxes are fractions between 0 and 1 of the top viewport', () => {
    document.body.innerHTML = '<button>One</button>';
    const box = collect({ offset: { x: 400, y: 0, width: 1000, height: 800 } })[0]!.data.box;
    expect(box[0]).toBeCloseTo(0.41, 2);
    for (const n of box) expect(n >= 0 && n <= 1).toBe(true);
  });

  it('reports a click with the same id as the snapshot, and ignores clicks in text boxes', () => {
    document.body.innerHTML = '<button id="b"><span id="s">Pay</span></button><input id="i" type="text" />';
    const [found] = collect({ offset: OFFSET });
    const span = document.getElementById('s')!;
    const clicked = clickableFromPath([span, document.getElementById('b')!, document.body]);
    expect(clicked && describeClicked(clicked).id).toBe(found!.data.id);
    expect(clickableFromPath([document.getElementById('i')!, document.body])).toBeNull();
  });
});

describe('finding the element the AI means', () => {
  beforeEach(() => {
    document.body.innerHTML = `
      <button>New</button><button>+ New</button><button aria-label="Settings"></button>
      <a href="/r">Reports</a>`;
  });

  it('prefers an exact text match, then a label match; role alone is not enough', () => {
    expect(findTarget({ text: '+ New' }, OFFSET, null)?.textContent).toBe('+ New');
    expect(findTarget({ aria_label: 'settings' }, OFFSET, null)?.getAttribute('aria-label')).toBe('Settings');
    expect(findTarget({ role: 'button' }, OFFSET, null)).toBeNull();
    expect(findTarget({ text: 'does not exist' }, OFFSET, null)).toBeNull();
  });

  it('scores exact above partial', () => {
    const [a, b] = collect({ offset: OFFSET });
    expect(matchScore(a!, { text: 'new' })).toBeGreaterThan(0);
    expect(matchScore(b!, { text: '+ New' })).toBeGreaterThan(matchScore(a!, { text: '+ New' }));
  });

  it('uses a CSS selector when given', () => {
    expect(findTarget({ selector: 'a[href="/r"]' }, OFFSET, null)?.textContent).toBe('Reports');
    expect(findTarget({ selector: '((' }, OFFSET, null)).toBeNull(); // invalid selector: no crash
  });
});

describe('merging frames into one snapshot', () => {
  const snap = (n: number, text = 'x'): ReturnType<typeof PageSnapshotMessageSchema.parse> =>
    PageSnapshotMessageSchema.parse({
      ...envelope(), type: 'page.snapshot', url: 'https://a.com/', title: 't', headings: [],
      elements: Array.from({ length: n }, (_, i) => ({ id: `e${i}${text}`, text, role: 'button', box: [0, 0, 0.1, 0.1] })),
    });

  it('keeps the top frame first and caps at 80', () => {
    const merged = mergeSnapshots(snap(70, 'top'), [snap(30, 'frame')]);
    expect(merged.elements).toHaveLength(80);
    expect(merged.elements[0]!.text).toBe('top');
    expect(PageSnapshotMessageSchema.safeParse(merged).success).toBe(true);
  });

  it('stays below one LiveKit packet even with long text', () => {
    const long = snap(80, 'y'.repeat(60));
    const merged = mergeSnapshots(long, []);
    expect(new TextEncoder().encode(JSON.stringify(merged)).byteLength).toBeLessThanOrEqual(MAX_SNAPSHOT_BYTES);
  });
});

describe('form fields', () => {
  it('are reported by their label only, never by what is inside; passwords never', () => {
    document.body.innerHTML = `
      <label>Guest Name <input type="text" value="SECRET-typed" /></label>
      <textarea placeholder="Address">SECRET-address</textarea>
      <label for="s">Room</label><select id="s"><option>SECRET-option</option></select>
      <label>Password <input type="password" value="SECRET-pw" /></label>`;
    const data = collect({ offset: OFFSET }).map((f) => f.data);
    expect(data.map((d) => [d.role, d.aria_label])).toEqual([
      ['textbox', 'Guest Name'],
      ['textbox', 'Address'],
      ['combobox', 'Room'],
    ]);
    expect(data.every((d) => d.text === '')).toBe(true);
    expect(JSON.stringify(data)).not.toContain('SECRET');
  });

  it('use the label next to the box when the app did not connect them', () => {
    document.body.innerHTML = `
      <div><label>Guest Name *</label><div><input placeholder="Enter guest full name" value="SECRET" /></div></div>
      <div><label>Two fields</label><input placeholder="first" /><input placeholder="second" /></div>`;
    const names = collect({ offset: OFFSET }).map((f) => f.data.aria_label);
    expect(names).toEqual(['Guest Name *', 'first', 'second']);
  });
});
