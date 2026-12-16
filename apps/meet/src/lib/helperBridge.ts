/**
 * The line between this page and the Showpath Helper extension.
 *
 * Chrome lets a web page talk to an extension ONLY if the extension lists the page in its
 * "externally_connectable" setting. We open one long-lived "port" with chrome.runtime.connect.
 * Everything that crosses the port is checked with Zod (packages/protocol/ts/bridge.ts).
 *
 * `chrome` is not part of the normal browser types, so only the tiny part we use is described here.
 */
import {
  HelperToMeetSchema,
  MeetToHelperSchema,
  type HelperToMeet,
  type MeetToHelper,
} from '@showpath/protocol';

interface ChromePort {
  postMessage(message: unknown): void;
  disconnect(): void;
  onMessage: { addListener(listener: (message: unknown) => void): void };
  onDisconnect: { addListener(listener: () => void): void };
}
interface ChromeRuntime {
  connect?: (extensionId: string) => ChromePort;
  lastError?: { message?: string };
}

function runtime(): ChromeRuntime | undefined {
  return (window as unknown as { chrome?: { runtime?: ChromeRuntime } }).chrome?.runtime;
}

/** True if this browser lets the page talk to extensions (Chrome, Edge, Brave...). */
export function browserSupportsHelper(): boolean {
  return typeof runtime()?.connect === 'function';
}

export interface HelperPort {
  /** Send a message to the Helper. Returns false if it was invalid (nothing sent) or the port is closed. */
  send(message: MeetToHelper): boolean;
  close(): void;
}

/** Open a port to the extension. Calls onMessage for every valid message and onClose when the port ends. */
export function openHelperPort(
  extensionId: string,
  onMessage: (message: HelperToMeet) => void,
  onClose: () => void,
): HelperPort | null {
  const connect = runtime()?.connect;
  if (typeof connect !== 'function') return null;

  let port: ChromePort;
  try {
    port = connect.call(runtime(), extensionId);
  } catch {
    return null; // invalid extension id
  }

  let open = true;
  port.onMessage.addListener((raw) => {
    const parsed = HelperToMeetSchema.safeParse(raw);
    if (parsed.success) onMessage(parsed.data);
    else console.warn('[helper] ignored an invalid message from the extension');
  });
  port.onDisconnect.addListener(() => {
    open = false;
    void runtime()?.lastError; // reading it marks the error as handled (no console noise)
    onClose();
  });

  return {
    send(message) {
      const checked = MeetToHelperSchema.safeParse(message);
      if (!checked.success || !open) return false;
      try {
        port.postMessage(checked.data);
        return true;
      } catch {
        return false;
      }
    },
    close() {
      if (!open) return;
      open = false;
      port.disconnect();
    },
  };
}
