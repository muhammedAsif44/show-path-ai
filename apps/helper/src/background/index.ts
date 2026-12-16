/**
 * The background script (an MV3 "service worker"). It is the extension's coordinator:
 *
 *   meeting page (apps/meet)  <--port-->  background  <--messages-->  content scripts (product tab)
 *
 * It sleeps when idle and can be restarted at any time, so anything that must survive is kept in
 * chrome.storage.session (cleared when the browser closes), never only in variables.
 * It has no network access of its own and holds no secrets.
 */
import { HelperToMeetSchema, MeetToHelperSchema, type HelperToMeet, type PageSnapshotMessage } from '@showpath/protocol';
import { z } from 'zod';

import { patternForDomain } from '../shared/domain';
import {
  ContentToBackgroundSchema,
  PopupToBackgroundSchema,
  type BackgroundToContent,
  type PopupState,
} from '../shared/internal';
import { isAllowedSender, urlMatchesDomain } from '../shared/match';
import { mergeSnapshots } from './merge';

const SCRIPT_ID = 'showpath-content';
const MEETING_KEY = 'meeting';
const GONE_ALARM = 'showpath-meet-gone';
/** If the meeting page stays away this long, the meeting is treated as over. */
const GONE_AFTER_MINUTES = 1;

const MeetingSchema = z.object({ meeting_id: z.string().uuid(), product_domain: z.string() });
type Meeting = z.infer<typeof MeetingSchema>;

/** Meeting pages connected right now. Lost when the worker sleeps; the page reconnects by itself. */
const ports = new Set<chrome.runtime.Port>();
/** Latest snapshot of each frame, per tab: tabId -> frameId -> snapshot. */
const frames = new Map<number, Map<number, PageSnapshotMessage>>();

// ---------- meeting state (survives worker sleep) ----------

async function getMeeting(): Promise<Meeting | null> {
  const stored = await chrome.storage.session.get(MEETING_KEY);
  const parsed = MeetingSchema.safeParse(stored[MEETING_KEY]);
  return parsed.success ? parsed.data : null;
}

async function setMeeting(meeting: Meeting | null): Promise<void> {
  if (meeting) await chrome.storage.session.set({ [MEETING_KEY]: meeting });
  else await chrome.storage.session.remove(MEETING_KEY);
}

function meetPatterns(): string[] {
  return chrome.runtime.getManifest().externally_connectable?.matches ?? [];
}

// ---------- state shown to the meeting page and the popup ----------

async function productTabs(meeting: Meeting): Promise<chrome.tabs.Tab[]> {
  const pattern = patternForDomain(meeting.product_domain);
  if (!pattern) return [];
  const tabs = await chrome.tabs.query({ url: pattern }).catch(() => []);
  return tabs.filter((t) => t.id !== undefined && urlMatchesDomain(t.url, meeting.product_domain));
}

/** Does the content script answer in this tab's top frame? */
async function tabHasContentScript(tabId: number): Promise<boolean> {
  const ping: BackgroundToContent = { kind: 'ping' };
  try {
    const answer: unknown = await chrome.tabs.sendMessage(tabId, ping, { frameId: 0 });
    return (answer as { pong?: boolean } | undefined)?.pong === true;
  } catch {
    return false;
  }
}

async function computeState(): Promise<PopupState> {
  const meeting = await getMeeting();
  const pattern = meeting ? patternForDomain(meeting.product_domain) : null;
  const permitted = pattern ? await chrome.permissions.contains({ origins: [pattern] }) : false;
  let found = false;
  if (meeting && permitted) {
    for (const tab of await productTabs(meeting)) {
      if (tab.id !== undefined && (await tabHasContentScript(tab.id))) {
        found = true;
        break;
      }
    }
  }
  return {
    state: { active: meeting !== null, permitted, product_tab_found: found },
    connected: ports.size > 0,
    pattern,
    domain: meeting?.product_domain ?? null,
  };
}

function postToMeet(message: HelperToMeet): void {
  const checked = HelperToMeetSchema.safeParse(message);
  if (!checked.success) {
    console.warn('[showpath-helper] refused to send an invalid message to the meeting page');
    return;
  }
  for (const port of ports) {
    try {
      port.postMessage(checked.data);
    } catch {
      ports.delete(port);
    }
  }
}

async function broadcastState(): Promise<void> {
  const { state } = await computeState();
  postToMeet({ kind: 'state', state });
}

let broadcastTimer: ReturnType<typeof setTimeout> | undefined;
/** Tabs fire many events while loading: tell the page once, a moment later. */
function broadcastSoon(): void {
  clearTimeout(broadcastTimer);
  broadcastTimer = setTimeout(() => void broadcastState(), 300);
}

// ---------- content scripts ----------

async function registerContentScript(pattern: string): Promise<void> {
  const existing = await chrome.scripting.getRegisteredContentScripts({ ids: [SCRIPT_ID] });
  if (existing.length > 0) await chrome.scripting.unregisterContentScripts({ ids: [SCRIPT_ID] });
  await chrome.scripting.registerContentScripts([
    {
      id: SCRIPT_ID,
      matches: [pattern],
      js: ['content.js'],
      allFrames: true,
      runAt: 'document_idle',
      persistAcrossSessions: false, // gone when the browser closes: only active during a meeting
    },
  ]);
}

async function unregisterContentScript(): Promise<void> {
  const existing = await chrome.scripting.getRegisteredContentScripts({ ids: [SCRIPT_ID] });
  if (existing.length > 0) await chrome.scripting.unregisterContentScripts({ ids: [SCRIPT_ID] });
}

async function tellTab(tabId: number, message: BackgroundToContent): Promise<void> {
  await chrome.tabs.sendMessage(tabId, message).catch(() => undefined); // tab without our script: fine
}

/** Turn the Helper on for this meeting: register the script and start it in tabs already open. */
async function activate(): Promise<void> {
  const meeting = await getMeeting();
  const pattern = meeting ? patternForDomain(meeting.product_domain) : null;
  if (!meeting || !pattern) return;
  if (!(await chrome.permissions.contains({ origins: [pattern] }))) return; // waits for the user's click

  await registerContentScript(pattern);
  for (const tab of await productTabs(meeting)) {
    if (tab.id === undefined) continue;
    await chrome.scripting
      .executeScript({ target: { tabId: tab.id, allFrames: true }, files: ['content.js'] })
      .catch(() => undefined);
    await tellTab(tab.id, { kind: 'start' });
  }
}

async function endMeeting(): Promise<void> {
  const meeting = await getMeeting();
  await setMeeting(null);
  await chrome.alarms.clear(GONE_ALARM);
  await unregisterContentScript().catch(() => undefined);
  if (meeting) {
    for (const tab of await productTabs(meeting)) {
      if (tab.id !== undefined) await tellTab(tab.id, { kind: 'stop' });
    }
    // Give the permission back: no access to the product site outside a meeting.
    const pattern = patternForDomain(meeting.product_domain);
    if (pattern) await chrome.permissions.remove({ origins: [pattern] }).catch(() => false);
  }
  frames.clear();
  await broadcastState();
}

/** Send an arrow command to every open tab of the product. */
async function forwardArrow(message: Extract<BackgroundToContent, { kind: 'arrow' }>): Promise<void> {
  const meeting = await getMeeting();
  if (!meeting) return;
  for (const tab of await productTabs(meeting)) {
    if (tab.id !== undefined) await tellTab(tab.id, message);
  }
}

// ---------- the meeting page connects ----------

chrome.runtime.onConnectExternal.addListener((port) => {
  if (!isAllowedSender(port.sender?.url ?? port.sender?.origin, meetPatterns())) {
    port.disconnect();
    return;
  }
  ports.add(port);
  void chrome.alarms.clear(GONE_ALARM);

  port.onMessage.addListener((raw: unknown) => void onMeetMessage(raw));
  port.onDisconnect.addListener(() => {
    ports.delete(port);
    // The page may only be reloading. If it stays away, the meeting is over.
    void getMeeting().then((meeting) => {
      if (meeting && ports.size === 0) {
        void chrome.alarms.create(GONE_ALARM, { delayInMinutes: GONE_AFTER_MINUTES });
      }
    });
  });
  void broadcastState();
});

async function onMeetMessage(raw: unknown): Promise<void> {
  const parsed = MeetToHelperSchema.safeParse(raw);
  if (!parsed.success) {
    console.warn('[showpath-helper] ignored an invalid message from the meeting page');
    return;
  }
  const msg = parsed.data;
  switch (msg.kind) {
    case 'hello': {
      if (!patternForDomain(msg.product_domain)) return;
      const previous = await getMeeting();
      if (previous && previous.product_domain !== msg.product_domain) await endMeeting();
      await setMeeting({ meeting_id: msg.meeting_id, product_domain: msg.product_domain });
      await activate();
      await broadcastState();
      // Not allowed yet: try to show the popup where the user can click "Allow".
      const state = await computeState();
      if (!state.state.permitted) {
        try {
          await chrome.action.openPopup();
        } catch {
          /* Chrome may refuse (no focused window). The meeting page tells the user what to click. */
        }
      }
      break;
    }
    case 'end':
      await endMeeting();
      break;
    case 'ping':
      await broadcastState();
      break;
    case 'arrow':
      await forwardArrow({ kind: 'arrow', message: msg.message });
      break;
  }
}

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === GONE_ALARM && ports.size === 0) void endMeeting();
});

// ---------- messages from content scripts and the popup ----------

chrome.runtime.onMessage.addListener((raw: unknown, sender, sendResponse) => {
  const popup = PopupToBackgroundSchema.safeParse(raw);
  if (popup.success) {
    void computeState().then(sendResponse);
    return true; // the answer comes later
  }

  const fromContent = ContentToBackgroundSchema.safeParse(raw);
  if (!fromContent.success || sender.id !== chrome.runtime.id) return false;
  const msg = fromContent.data;

  if (msg.kind === 'content.hello') {
    void getMeeting().then((meeting) => {
      const ok = meeting !== null && urlMatchesDomain(sender.tab?.url ?? sender.url, meeting.product_domain);
      const answer: BackgroundToContent = { kind: ok ? 'start' : 'stop' };
      sendResponse(answer);
      if (ok) broadcastSoon();
    });
    return true;
  }

  void onContentEvent(msg.message, sender);
  return false;
});

async function onContentEvent(message: Extract<z.infer<typeof ContentToBackgroundSchema>, { kind: 'content.event' }>['message'], sender: chrome.runtime.MessageSender): Promise<void> {
  const meeting = await getMeeting();
  const tabId = sender.tab?.id;
  if (!meeting || tabId === undefined || !urlMatchesDomain(sender.tab?.url, meeting.product_domain)) return;
  if (sender.tab?.active !== true) return; // only the tab the customer is looking at

  const frameId = sender.frameId ?? 0;
  if (message.type === 'page.snapshot') {
    const perTab = frames.get(tabId) ?? new Map<number, PageSnapshotMessage>();
    frames.set(tabId, perTab);
    perTab.set(frameId, message);
    const top = perTab.get(0);
    if (!top) return; // wait for the top frame
    const others = [...perTab.entries()].filter(([id]) => id !== 0).map(([, snap]) => snap);
    postToMeet({ kind: 'event', message: mergeSnapshots(top, others) });
    return;
  }
  if (message.type === 'page.changed') {
    if (frameId !== 0) return;
    frames.delete(tabId); // frames of the old page are gone
  }
  postToMeet({ kind: 'event', message });
}

// ---------- permission and tab changes ----------

chrome.permissions.onAdded.addListener(() => {
  void activate().then(broadcastState);
});
chrome.permissions.onRemoved.addListener(broadcastSoon);
chrome.tabs.onUpdated.addListener((_id, change) => {
  if (change.status !== undefined || change.url !== undefined) broadcastSoon();
});
chrome.tabs.onRemoved.addListener((tabId) => {
  frames.delete(tabId);
  broadcastSoon();
});
chrome.tabs.onCreated.addListener(broadcastSoon);
