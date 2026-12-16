/**
 * A page can have several frames (iframes). Each frame's content script sends its own snapshot.
 * Here they are joined into ONE page.snapshot: the top frame's url/title/headings, then every
 * frame's elements, at most 80, and small enough for one LiveKit data packet.
 */
import { envelope, type PageSnapshotMessage } from '@showpath/protocol';

/** The protocol allows at most 80 elements in one snapshot. */
const MAX_SNAPSHOT_ELEMENTS = 80;

/** LiveKit packets hold 15 KiB; leave room for the envelope. */
export const MAX_SNAPSHOT_BYTES = 14 * 1024;

const encoder = new TextEncoder();

export function mergeSnapshots(
  top: PageSnapshotMessage,
  others: readonly PageSnapshotMessage[],
): PageSnapshotMessage {
  const elements = [top, ...others].flatMap((s) => s.elements).slice(0, MAX_SNAPSHOT_ELEMENTS);
  const merged: PageSnapshotMessage = { ...top, ...envelope(), elements };
  while (merged.elements.length > 0 && encoder.encode(JSON.stringify(merged)).byteLength > MAX_SNAPSHOT_BYTES) {
    merged.elements = merged.elements.slice(0, -1);
  }
  return merged;
}
