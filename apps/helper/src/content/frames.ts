/**
 * Where is this frame inside the top page? A button inside an iframe reports its box as
 * a fraction of the TOP viewport, so it lines up with what the customer shares.
 *
 * How: a child frame asks its parent window "where am I?" with postMessage. The parent's
 * content script finds the <iframe> whose window sent the question (comparing windows is allowed
 * even across origins), adds its own offset (asking its own parent first), and answers.
 */
import type { FrameOffset } from './collect';

const ASK = 'showpath-helper:where-am-i';
const ANSWER = 'showpath-helper:you-are-here';

const isTop = (): boolean => window.parent === window;

function topOffset(): FrameOffset {
  return { x: 0, y: 0, width: innerWidth || 1, height: innerHeight || 1 };
}

function iframeFor(source: MessageEventSource | null): HTMLIFrameElement | null {
  for (const frame of document.querySelectorAll('iframe, frame')) {
    if ((frame as HTMLIFrameElement).contentWindow === source) return frame as HTMLIFrameElement;
  }
  return null;
}

/** Ask the parent frame for our offset. Resolves with the top-frame default after 400 ms. */
function askParent(): Promise<FrameOffset> {
  return new Promise((resolve) => {
    const nonce = Math.random().toString(36).slice(2);
    const done = (offset: FrameOffset | null) => {
      removeEventListener('message', onAnswer);
      clearTimeout(timer);
      resolve(offset ?? topOffset());
    };
    const onAnswer = (event: MessageEvent) => {
      if (event.source !== window.parent) return;
      const data = event.data as { type?: string; nonce?: string; offset?: FrameOffset } | null;
      if (data?.type === ANSWER && data.nonce === nonce && data.offset) done(data.offset);
    };
    const timer = setTimeout(() => done(null), 400);
    addEventListener('message', onAnswer);
    window.parent.postMessage({ type: ASK, nonce }, '*');
  });
}

let cached: { at: number; offset: FrameOffset } | null = null;

/** Offset of this frame in the top viewport. Cached for a moment (the page may scroll or resize). */
export async function frameOffset(): Promise<FrameOffset> {
  if (isTop()) return topOffset();
  if (cached && Date.now() - cached.at < 300) return cached.offset;
  const offset = await askParent();
  cached = { at: Date.now(), offset };
  return offset;
}

/** Answer questions from child frames. Call once. Returns a function that stops answering. */
export function answerChildFrames(): () => void {
  const onAsk = async (event: MessageEvent) => {
    const data = event.data as { type?: string; nonce?: string } | null;
    if (data?.type !== ASK || typeof data.nonce !== 'string' || event.source === null) return;
    const frame = iframeFor(event.source);
    if (!frame) return;
    const rect = frame.getBoundingClientRect();
    const mine = await frameOffset();
    const offset: FrameOffset = { ...mine, x: mine.x + rect.left, y: mine.y + rect.top };
    (event.source as Window).postMessage({ type: ANSWER, nonce: data.nonce, offset }, '*');
  };
  addEventListener('message', onAsk);
  return () => removeEventListener('message', onAsk);
}
