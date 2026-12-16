/**
 * The content script: runs inside the product page (every frame) ONLY while a meeting is active.
 *
 *  - Reads visible clickable elements and sends "page.snapshot" (on load and when the page changes).
 *  - Reports "click" and "page.changed" (also single-page-app navigation).
 *  - Draws the arrow when the background script forwards "arrow.show".
 *
 * It never reads what the user typed (see collect.ts) and never talks to any server:
 * its only contact is the extension's background script.
 */
import { envelope, safeParseMessage, type ArrowShowMessage } from '@showpath/protocol';

import { BackgroundToContentSchema, type ContentToBackground } from '../shared/internal';
import {
  clickableFromPath,
  collect,
  describeClicked,
  findTarget,
  hash,
  headings,
  openShadowRoots,
} from './collect';
import { answerChildFrames, frameOffset } from './frames';
import { ArrowOverlay, OVERLAY_TAG } from './overlay';
import { safeUrl } from './url';

const DEBOUNCE_MS = 500;
const FIND_FOR_MS = 4000;
const FIND_EVERY_MS = 250;

declare global {
  interface Window {
    __showpathHelperLoaded?: boolean;
  }
}

interface NavigationLike extends EventTarget {
  addEventListener(type: 'currententrychange', listener: () => void): void;
  removeEventListener(type: 'currententrychange', listener: () => void): void;
}

const isTop = window.parent === window;
const overlay = new ArrowOverlay();

let active = false;
let teardown: Array<() => void> = [];
let snapshotTimer: number | undefined;
let lastSignature = '';
let lastUrl = '';
let findTimer: number | undefined;

/** Send a protocol message to the background script after checking it with Zod. */
function send(message: unknown): void {
  const checked = safeParseMessage(message);
  if (!checked.success) {
    console.warn('[showpath-helper] dropped an invalid message', checked.error.issues[0]?.message);
    return;
  }
  const type = checked.data.type;
  if (type !== 'page.snapshot' && type !== 'page.changed' && type !== 'click') return;
  const payload = { kind: 'content.event', message: checked.data } as ContentToBackground;
  chrome.runtime.sendMessage(payload).catch(() => {
    // "Extension context invalidated" (the extension was reloaded) or the worker is gone: stop quietly.
    stop();
  });
}

async function snapshot(): Promise<void> {
  if (!active) return;
  const offset = await frameOffset();
  const found = collect({ offset, skip: overlay.element });
  watchNewShadowRoots();

  const url = safeUrl(location.href);
  const elements = found.map((f) => f.data);
  // Ignore tiny moves (scroll jitter): round boxes to 2 decimals for the comparison only.
  const signature = hash(
    JSON.stringify([
      url,
      document.title,
      elements.map((e) => [e.id, e.box.map((n) => Math.round(n * 50))]),
    ]),
  );
  if (signature === lastSignature) return;
  lastSignature = signature;

  send({
    ...envelope(),
    type: 'page.snapshot',
    url,
    title: document.title.slice(0, 200),
    headings: headings(),
    elements,
  });
}

function scheduleSnapshot(delay = DEBOUNCE_MS): void {
  clearTimeout(snapshotTimer);
  snapshotTimer = window.setTimeout(() => {
    checkUrl();
    void snapshot();
  }, delay);
}

/** Top frame only: tell the AI when the address changed (links, history changes, hash routes). */
function checkUrl(): void {
  const url = safeUrl(location.href);
  if (url === lastUrl) return;
  const first = lastUrl === '';
  lastUrl = url;
  if (isTop && !first) {
    send({ ...envelope(), type: 'page.changed', url, title: document.title.slice(0, 200) });
  }
}

let observer: MutationObserver | null = null;
const watched = new WeakSet<ShadowRoot>();
const OBSERVE: MutationObserverInit = {
  childList: true,
  subtree: true,
  characterData: true,
  attributes: true,
  attributeFilter: ['hidden', 'style', 'class', 'aria-hidden', 'aria-expanded', 'open', 'disabled'],
};

/** MutationObserver does not look inside shadow roots by itself, so watch each open one too. */
function watchNewShadowRoots(): void {
  if (!observer) return;
  for (const root of openShadowRoots()) {
    if (!watched.has(root)) {
      watched.add(root);
      observer.observe(root, OBSERVE);
    }
  }
}

function isOurOwnChange(records: MutationRecord[]): boolean {
  return (
    records.every((r) =>
      [...r.addedNodes, ...r.removedNodes].every((n) => n.nodeName.toLowerCase() === OVERLAY_TAG),
    ) && records.every((r) => r.addedNodes.length + r.removedNodes.length > 0)
  );
}

function onClick(event: MouseEvent): void {
  if (!event.isTrusted || !active) return;
  const el = clickableFromPath(event.composedPath());
  if (!el || overlay.element?.contains(el)) return;
  send({ ...envelope(), type: 'click', element: describeClicked(el) });
  scheduleSnapshot(DEBOUNCE_MS);
}

function start(): void {
  if (active) return;
  active = true;
  lastSignature = '';
  lastUrl = safeUrl(location.href); // no "page.changed" for the page we start on

  observer = new MutationObserver((records) => {
    if (!isOurOwnChange(records)) scheduleSnapshot();
  });
  observer.observe(document, OBSERVE);

  const onScrollOrResize = () => scheduleSnapshot();
  const onNavigate = () => scheduleSnapshot(150);
  addEventListener('scroll', onScrollOrResize, { capture: true, passive: true });
  addEventListener('resize', onScrollOrResize);
  addEventListener('popstate', onNavigate);
  addEventListener('hashchange', onNavigate);
  addEventListener('pageshow', onNavigate);
  document.addEventListener('click', onClick, { capture: true });
  const navigation = (window as unknown as { navigation?: NavigationLike }).navigation;
  navigation?.addEventListener('currententrychange', onNavigate);

  teardown = [
    answerChildFrames(),
    () => observer?.disconnect(),
    () => removeEventListener('scroll', onScrollOrResize, { capture: true }),
    () => removeEventListener('resize', onScrollOrResize),
    () => removeEventListener('popstate', onNavigate),
    () => removeEventListener('hashchange', onNavigate),
    () => removeEventListener('pageshow', onNavigate),
    () => document.removeEventListener('click', onClick, { capture: true }),
    () => navigation?.removeEventListener('currententrychange', onNavigate),
  ];
  scheduleSnapshot(100);
}

function stop(): void {
  active = false;
  clearTimeout(snapshotTimer);
  clearInterval(findTimer);
  for (const undo of teardown) undo();
  teardown = [];
  observer = null;
  overlay.clear();
}

/** Look for the target for a few seconds (the page may still be loading), then point at it. */
function showArrow(message: ArrowShowMessage): void {
  clearInterval(findTimer);
  const startedAt = Date.now();
  const dummy = { x: 0, y: 0, width: 1, height: 1 };
  const attempt = (): boolean => {
    const el = findTarget(message.target, dummy, overlay.element);
    if (el) {
      overlay.show(el, message.label, message.step_id, message.color);
      return true;
    }
    return false;
  };
  if (attempt()) return;
  findTimer = window.setInterval(() => {
    if (attempt() || Date.now() - startedAt > FIND_FOR_MS) clearInterval(findTimer);
  }, FIND_EVERY_MS);
}

function clearArrow(stepId: string | undefined): void {
  if (stepId !== undefined && overlay.stepId !== null && overlay.stepId !== stepId) return;
  clearInterval(findTimer);
  overlay.clear();
}

function main(): void {
  if (window.__showpathHelperLoaded) return; // injected twice (registered script + manual): run once
  window.__showpathHelperLoaded = true;

  chrome.runtime.onMessage.addListener((raw, _sender, sendResponse) => {
    const parsed = BackgroundToContentSchema.safeParse(raw);
    if (!parsed.success) return false;
    const msg = parsed.data;
    switch (msg.kind) {
      case 'start':
        start();
        break;
      case 'stop':
        stop();
        break;
      case 'ping':
        sendResponse({ pong: true, active });
        return false;
      case 'arrow':
        if (!active) break;
        if (msg.message.type === 'arrow.show') showArrow(msg.message);
        else clearArrow(msg.message.step_id);
        break;
    }
    return false;
  });

  // Ask the background script whether a meeting is active (it answers start or stop).
  const hello: ContentToBackground = { kind: 'content.hello' };
  chrome.runtime
    .sendMessage(hello)
    .then((answer: unknown) => {
      const parsed = BackgroundToContentSchema.safeParse(answer);
      if (parsed.success && parsed.data.kind === 'start') start();
    })
    .catch(() => undefined);
}

main();
