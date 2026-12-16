/**
 * Reads the visible clickable elements of the page. PRIVACY: this file never reads what a
 * user typed. Text boxes, text areas, selects and editable regions are skipped completely,
 * and the text of a clickable thing that contains one is dropped.
 */
import type { z } from 'zod';
import type { PageElementSchema } from '@showpath/protocol';

export type PageElement = z.infer<typeof PageElementSchema>;

export const MAX_ELEMENTS = 80;
const MAX_TEXT = 60;

/** Where this frame sits inside the top page, in CSS pixels. The top frame is { x: 0, y: 0 }. */
export interface FrameOffset {
  x: number;
  y: number;
  /** Size of the top page's viewport. Boxes are sent as fractions of it. */
  width: number;
  height: number;
}

/** A found element plus what we need to find it again. */
export interface Found {
  element: Element;
  data: PageElement;
  /** Normalised name used for matching (text, else accessible name). */
  name: string;
}

const CLICKABLE =
  'a[href], button, summary, [role="button"], [role="link"], [role="menuitem"], [role="menuitemcheckbox"], [role="menuitemradio"], [role="tab"], [role="option"], [role="checkbox"], [role="switch"], [role="radio"], [role="treeitem"], input[type="button"], input[type="submit"], input[type="reset"], input[type="image"], input[type="checkbox"], input[type="radio"]';

/** Things where the user types or picks a value. Never read, never reported. */
const VALUE_HOLDERS =
  'input:not([type="button"]):not([type="submit"]):not([type="reset"]):not([type="image"]):not([type="checkbox"]):not([type="radio"]), textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="searchbox"], [role="combobox"], [role="spinbutton"], [role="slider"]';

const IMPLICIT_ROLE: Record<string, string> = {
  a: 'link',
  button: 'button',
  summary: 'button',
};

/** Small, stable text hash (FNV-1a). Not for security, only to make short ids. */
export function hash(text: string): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i += 1) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(36);
}

export function clean(text: string | null | undefined, max = MAX_TEXT): string {
  const flat = (text ?? '').replace(/\s+/g, ' ').trim();
  return flat.length > max ? `${flat.slice(0, max - 1)}…` : flat;
}

/** Fields a step can point at ("type the guest name"). Only their label is read, never a value. */
const FIELDS =
  'input:not([type="button"]):not([type="submit"]):not([type="reset"]):not([type="image"]):not([type="checkbox"]):not([type="radio"]):not([type="hidden"]):not([type="password"]), textarea, select';

/** A <label> next to the field but not connected to it (many apps forget the `for` attribute).
 *  Only when the box around them holds exactly one field, so we never take a neighbour's name. */
function nearbyLabel(el: Element): string {
  let box = el.parentElement;
  for (let depth = 0; box && depth < 3; depth += 1, box = box.parentElement) {
    if (box.querySelectorAll(FIELDS).length !== 1) return '';
    const labels = box.querySelectorAll('label:not([for])');
    if (labels.length === 1 && !labels[0]?.querySelector(FIELDS)) return clean(labels[0]?.textContent);
  }
  return '';
}

/** The fixed label of a form field: aria, <label> (without the field inside it) or placeholder. */
function fieldName(el: Element): string {
  const label = (el as HTMLInputElement).labels?.[0]?.cloneNode(true) as HTMLElement | undefined;
  label?.querySelectorAll('input, textarea, select, [contenteditable]').forEach((n) => n.remove());
  return (
    clean(el.getAttribute('aria-label')) ||
    clean(label?.textContent) ||
    nearbyLabel(el) ||
    clean(el.getAttribute('placeholder')) ||
    clean(el.getAttribute('title'))
  );
}

export function roleOf(el: Element): string {
  const explicit = el.getAttribute('role')?.trim().split(/\s+/)[0];
  if (explicit) return explicit;
  const tag = el.tagName.toLowerCase();
  if (tag === 'textarea') return 'textbox';
  if (tag === 'select') return 'combobox';
  if (tag === 'input') {
    const type = (el.getAttribute('type') ?? 'text').toLowerCase();
    if (type === 'checkbox' || type === 'radio') return type;
    return ['button', 'submit', 'reset', 'image'].includes(type) ? 'button' : 'textbox';
  }
  return IMPLICIT_ROLE[tag] ?? 'button';
}

/** True if the element, or something inside it, lets the user type or pick a value. */
function holdsUserValue(el: Element): boolean {
  return el.matches(VALUE_HOLDERS) || el.querySelector(VALUE_HOLDERS) !== null;
}

/** Visible text of a clickable element, without anything typed. */
function textOf(el: Element): string {
  const tag = el.tagName.toLowerCase();
  if (tag === 'input') {
    // Only the fixed label of a button-like input. Checkbox and radio values are not text.
    const type = (el.getAttribute('type') ?? '').toLowerCase();
    return ['button', 'submit', 'reset'].includes(type) ? clean(el.getAttribute('value')) : '';
  }
  if (holdsUserValue(el)) return '';
  const inner = el instanceof HTMLElement ? el.innerText : undefined;
  return clean(inner ?? el.textContent);
}

/** The name a screen reader would say: aria-label, aria-labelledby, title, image alt, svg title. */
function accessibleName(el: Element): string {
  const aria = clean(el.getAttribute('aria-label'));
  if (aria) return aria;
  const labelledBy = el.getAttribute('aria-labelledby');
  if (labelledBy) {
    const root = el.getRootNode() as Document | ShadowRoot;
    const text = labelledBy
      .split(/\s+/)
      .map((id) => root.getElementById?.(id)?.textContent ?? '')
      .join(' ');
    if (clean(text)) return clean(text);
  }
  const title = clean(el.getAttribute('title'));
  if (title) return title;
  const alt = clean(el.querySelector('img[alt]')?.getAttribute('alt'));
  if (alt) return alt;
  return clean(el.querySelector('svg > title')?.textContent);
}

function isRendered(el: Element, rect: DOMRect): boolean {
  if (rect.width < 4 || rect.height < 4) return false;
  const check = (el as Element & { checkVisibility?: (o: object) => boolean }).checkVisibility;
  if (typeof check === 'function') {
    return check.call(el, { checkOpacity: true, checkVisibilityCSS: true });
  }
  const style = getComputedStyle(el);
  return style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0';
}

function inViewport(rect: DOMRect): boolean {
  return (
    rect.bottom > 0 && rect.right > 0 && rect.top < innerHeight && rect.left < innerWidth
  );
}

function fraction(value: number): number {
  return Math.min(1, Math.max(0, Math.round(value * 1000) / 1000));
}

/** Box as fractions (0 to 1) of the top page's viewport. */
export function boxOf(rect: DOMRect, offset: FrameOffset): [number, number, number, number] {
  const x = fraction((rect.left + offset.x) / offset.width);
  const y = fraction((rect.top + offset.y) / offset.height);
  const right = fraction((rect.right + offset.x) / offset.width);
  const bottom = fraction((rect.bottom + offset.y) / offset.height);
  return [x, y, fraction(right - x), fraction(bottom - y)];
}

/** Every element under root, including inside OPEN shadow roots (closed ones cannot be read). */
function* deepQueryAll(root: ParentNode, selector: string): Generator<Element> {
  yield* root.querySelectorAll(selector);
  for (const host of root.querySelectorAll('*')) {
    if (host.shadowRoot) yield* deepQueryAll(host.shadowRoot, selector);
  }
}

/** The ids we gave, so a click can be reported with the same id as in the snapshot. */
const idOf = new WeakMap<Element, string>();

function keyOf(el: Element, role: string, text: string, name: string): string {
  const href = el.tagName === 'A' ? (el.getAttribute('href') ?? '') : '';
  // Keep the path of a link, not its query: ids must not change with tracking parameters.
  const path = href.split(/[?#]/)[0] ?? '';
  return hash([el.tagName, role, text, name, path].join('|'));
}

export interface CollectOptions {
  offset: FrameOffset;
  /** Also elements that are drawn but scrolled out of view. Used to find an arrow target. */
  includeOffscreen?: boolean;
  /** Elements to ignore (our own overlay). */
  skip?: Element | null;
  limit?: number;
}

/** Visible clickable elements of this frame, in page order. */
export function collect(options: CollectOptions): Found[] {
  const { offset, includeOffscreen = false, skip = null, limit = MAX_ELEMENTS } = options;
  const found: Found[] = [];
  const seen = new Map<string, number>();

  for (const el of deepQueryAll(document, `${CLICKABLE}, ${FIELDS}`)) {
    if (found.length >= limit) break;
    if (skip?.contains(el)) continue;
    const field = el.matches(FIELDS);
    if (!field && el.matches(VALUE_HOLDERS)) continue;
    if ((el as HTMLButtonElement).disabled) continue;
    if (el.closest('[aria-hidden="true"], [inert]')) continue;

    const rect = el.getBoundingClientRect();
    if (!isRendered(el, rect)) continue;
    if (!includeOffscreen && !inViewport(rect)) continue;

    const role = roleOf(el);
    const text = field ? '' : textOf(el);
    const name = field ? fieldName(el) : accessibleName(el);
    if (field && !name) continue;
    const key = keyOf(el, role, text, name);
    const n = seen.get(key) ?? 0;
    seen.set(key, n + 1);
    const id = `e${key}${n === 0 ? '' : `-${n}`}`;
    idOf.set(el, id);

    const data: PageElement = { id, text, role, box: boxOf(rect, offset) };
    // The protocol has no "title" field, so an icon-only button's name goes in aria_label.
    if (name) data.aria_label = name;
    found.push({ element: el, data, name: (text || name).toLowerCase() });
  }
  return found;
}

/** The nearest clickable thing around a click, looking through shadow DOM. */
export function clickableFromPath(path: EventTarget[]): Element | null {
  for (const node of path) {
    if (!(node instanceof Element)) continue;
    if (node.matches(FIELDS)) return fieldName(node) ? node : null; // by its label only
    if (node.matches(VALUE_HOLDERS) && !node.matches(CLICKABLE)) return null; // typing, not clicking
    if (node.matches(CLICKABLE)) return node;
  }
  return null;
}

/** Describe a clicked element for the "click" message (same id as the snapshot when possible). */
export function describeClicked(el: Element): { id: string; text: string; role: string } {
  const role = roleOf(el);
  const field = el.matches(FIELDS);
  const text = field ? '' : textOf(el);
  const known = idOf.get(el);
  const id = known ?? `e${keyOf(el, role, text, field ? fieldName(el) : accessibleName(el))}`;
  return { id, text, role };
}

/** Visible headings (h1 to h3), max 10. */
export function headings(): string[] {
  const out: string[] = [];
  for (const el of deepQueryAll(document, 'h1, h2, h3')) {
    const rect = el.getBoundingClientRect();
    if (!isRendered(el, rect) || !inViewport(rect)) continue;
    const text = clean(el instanceof HTMLElement ? el.innerText : el.textContent, 80);
    if (text) out.push(text);
    if (out.length >= 10) break;
  }
  return out;
}

export interface Target {
  text?: string | undefined;
  role?: string | undefined;
  aria_label?: string | undefined;
  selector?: string | undefined;
}

const norm = (value: string | undefined): string => (value ?? '').replace(/\s+/g, ' ').trim().toLowerCase();

/** How well an element fits what the AI described. 0 means "not this one". */
export function matchScore(found: Found, target: Target): number {
  const wantText = norm(target.text);
  const wantAria = norm(target.aria_label);
  let score = 0;
  if (wantAria) {
    const aria = norm(found.data.aria_label);
    if (aria === wantAria) score += 4;
    else if (aria && (aria.includes(wantAria) || wantAria.includes(aria))) score += 2;
  }
  if (wantText) {
    const text = norm(found.data.text);
    if (text === wantText) score += 3;
    else if (text && text.includes(wantText)) score += 1.5;
    else if (!text && norm(found.data.aria_label) === wantText) score += 2.5; // icon-only button
  }
  if (score === 0) return 0; // role alone is never enough
  if (target.role && found.data.role === target.role) score += 1;
  return score;
}

/** Find the element the AI wants to point at. Selector wins; then the best text/label match. */
export function findTarget(target: Target, offset: FrameOffset, skip: Element | null): Element | null {
  if (target.selector) {
    try {
      for (const el of deepQueryAll(document, target.selector)) {
        if (!skip?.contains(el) && isRendered(el, el.getBoundingClientRect())) return el;
      }
    } catch {
      /* an invalid selector: fall through to text matching */
    }
  }
  let best: { el: Element; score: number } | null = null;
  for (const found of collect({ offset, includeOffscreen: true, skip, limit: 1000 })) {
    const score = matchScore(found, target);
    if (score > 0 && (best === null || score > best.score)) best = { el: found.element, score };
  }
  return best?.el ?? null;
}

/** All open shadow roots in the page (so the page-change watcher can observe them too). */
export function openShadowRoots(): ShadowRoot[] {
  const roots: ShadowRoot[] = [];
  const walk = (root: ParentNode) => {
    for (const host of root.querySelectorAll('*')) {
      if (host.shadowRoot) {
        roots.push(host.shadowRoot);
        walk(host.shadowRoot);
      }
    }
  };
  walk(document);
  return roots;
}
