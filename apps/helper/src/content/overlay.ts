/**
 * The arrow overlay. Everything lives inside a Shadow DOM, so the page's CSS cannot change how
 * the arrow looks and our CSS cannot change the page. The overlay ignores the mouse
 * (pointer-events: none): the customer clicks the real button, not the arrow.
 *
 * Look: coral (#FF6B4A) arrow + glowing outline around the element + a short label.
 */
export const OVERLAY_TAG = 'showpath-helper-overlay';

const CORAL = '#FF6B4A';
const GAP = 12; // space between the element and the arrow tip
const ARROW = 44; // arrow size in px
const EDGE = 8; // keep the label this far from the window edge

type Side = 'left' | 'right' | 'top' | 'bottom';

const CSS = `
:host { all: initial; }
.layer { position: fixed; inset: 0; pointer-events: none; z-index: 2147483647; }
.outline {
  position: fixed; box-sizing: border-box; border: 3px solid var(--arrow); border-radius: 8px;
  box-shadow: 0 0 0 4px color-mix(in srgb, var(--arrow) 28%, transparent), 0 0 18px 6px color-mix(in srgb, var(--arrow) 55%, transparent);
  animation: glow 1.6s ease-in-out infinite;
}
.pointer { position: fixed; display: flex; align-items: center; gap: 6px; }
.pointer.top, .pointer.bottom { flex-direction: column; }
.pointer.left, .pointer.right { flex-direction: row; }
svg { width: ${ARROW}px; height: ${ARROW}px; flex: none; filter: drop-shadow(0 2px 3px rgba(20,18,43,.35)); animation: bob .9s ease-in-out infinite; }
/* The arrow bobs toward the element. */
.pointer.top svg { --dx: 0; --dy: 6px; }
.pointer.bottom svg { --dx: 0; --dy: -6px; }
.pointer.left svg { --dx: 6px; --dy: 0; }
.pointer.right svg { --dx: -6px; --dy: 0; }
.label {
  font: 600 14px/1.25 Poppins, system-ui, -apple-system, 'Segoe UI', sans-serif;
  color: #fff; background: var(--arrow); padding: 6px 12px; border-radius: 999px;
  white-space: nowrap; max-width: 260px; overflow: hidden; text-overflow: ellipsis;
  box-shadow: 0 4px 12px rgba(20,18,43,.28);
}
@keyframes glow { 50% { box-shadow: 0 0 0 6px color-mix(in srgb, var(--arrow) 20%, transparent), 0 0 26px 10px color-mix(in srgb, var(--arrow) 70%, transparent); } }
@keyframes bob { 50% { transform: translate(var(--dx), var(--dy)); } }
@media (prefers-reduced-motion: reduce) { .outline, svg { animation: none; } }
`;

/** Arrow drawn pointing to the RIGHT; CSS rotates it for the other sides. */
const ARROW_SVG = (rotate: number) =>
  `<svg viewBox="0 0 48 48" aria-hidden="true" style="rotate: ${rotate}deg"><path d="M4 18h24V8l16 16-16 16V30H4z" style="fill: var(--arrow)" stroke="#fff" stroke-width="3" stroke-linejoin="round"/></svg>`;

// The arrow sits on the side named here and points toward the element (it is drawn pointing right).
const POINTS_TOWARD: Record<Side, number> = { left: 0, right: 180, top: 90, bottom: 270 };

/** Choose the side of the element that has the most free room for the arrow and label. */
export function chooseSide(rect: DOMRect, width: number, height: number): Side {
  const room: Record<Side, number> = {
    left: rect.left,
    right: width - rect.right,
    top: rect.top,
    bottom: height - rect.bottom,
  };
  const need = ARROW + GAP + 120;
  // Prefer left (reads naturally), then top, then right, then bottom.
  const order: Side[] = ['left', 'top', 'right', 'bottom'];
  const fits = order.find(
    (side) => room[side] >= (side === 'left' || side === 'right' ? need : ARROW + GAP + 36),
  );
  return fits ?? order.reduce((a, b) => (room[a] >= room[b] ? a : b));
}

export class ArrowOverlay {
  private host: HTMLElement | null = null;
  private outline: HTMLDivElement | null = null;
  private pointer: HTMLDivElement | null = null;
  private label: HTMLSpanElement | null = null;
  private frame = 0;
  private lastKey = '';
  stepId: string | null = null;
  private target: Element | null = null;

  /** The overlay's host element (so the collector can skip it). */
  get element(): HTMLElement | null {
    return this.host;
  }

  get visible(): boolean {
    return this.target !== null;
  }

  /** Point at an element. Scrolls it gently into view first if it is off screen. */
  show(target: Element, label: string, stepId: string, color: string = CORAL): void {
    this.ensure();
    this.host!.style.setProperty('--arrow', color);
    this.target = target;
    this.stepId = stepId;
    this.label!.textContent = label;
    this.lastKey = '';

    const rect = target.getBoundingClientRect();
    const offscreen =
      rect.bottom < 0 || rect.top > innerHeight || rect.right < 0 || rect.left > innerWidth;
    if (offscreen) {
      const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
      target.scrollIntoView({
        block: 'center',
        inline: 'nearest',
        behavior: calm ? 'auto' : 'smooth',
      });
    }
    cancelAnimationFrame(this.frame);
    this.follow();
  }

  /** Remove the arrow completely (no leftovers in the page). */
  clear(): void {
    cancelAnimationFrame(this.frame);
    this.target = null;
    this.stepId = null;
    this.host?.remove();
    this.host = this.outline = this.pointer = this.label = null;
  }

  private ensure(): void {
    if (this.host?.isConnected) return;
    const host = document.createElement(OVERLAY_TAG);
    const root = host.attachShadow({ mode: 'open' });
    const style = document.createElement('style');
    style.textContent = CSS;
    const layer = document.createElement('div');
    layer.className = 'layer';
    this.outline = document.createElement('div');
    this.outline.className = 'outline';
    this.pointer = document.createElement('div');
    this.pointer.className = 'pointer';
    this.label = document.createElement('span');
    this.label.className = 'label';
    layer.append(this.outline, this.pointer);
    root.append(style, layer);
    document.documentElement.append(host);
    this.host = host;
  }

  /** Runs every animation frame while an arrow is shown; only touches the DOM when the target moved. */
  private follow = (): void => {
    const target = this.target;
    if (!target || !this.host || !this.outline || !this.pointer || !this.label) return;
    this.frame = requestAnimationFrame(this.follow);

    if (!target.isConnected) {
      this.layoutHidden(true); // the page removed the element: hide until it comes back
      return;
    }
    const rect = target.getBoundingClientRect();
    const width = document.documentElement.clientWidth || innerWidth;
    const height = document.documentElement.clientHeight || innerHeight;
    const key = [rect.left, rect.top, rect.width, rect.height, width, height]
      .map((n) => Math.round(n))
      .join(',');
    if (key === this.lastKey) return;
    this.lastKey = key;

    const visible = rect.width > 0 && rect.height > 0;
    this.layoutHidden(!visible);
    if (!visible) return;

    const o = this.outline.style;
    o.left = `${rect.left - 4}px`;
    o.top = `${rect.top - 4}px`;
    o.width = `${rect.width + 8}px`;
    o.height = `${rect.height + 8}px`;

    const side = chooseSide(rect, width, height);
    this.pointer.className = `pointer ${side}`;
    // Rebuild the arrow only when its direction changes.
    const wanted = ARROW_SVG(POINTS_TOWARD[side]);
    if (this.pointer.dataset.side !== side) {
      this.pointer.dataset.side = side;
      this.pointer.replaceChildren();
      this.pointer.insertAdjacentHTML('afterbegin', wanted);
      const arrow = this.pointer.firstElementChild;
      // The arrow must touch the element's side, the label sits further away.
      if (arrow && (side === 'left' || side === 'top')) arrow.before(this.label);
      else arrow?.after(this.label);
    }
    // Position the pointer box so the arrow tip sits GAP px from the element.
    const p = this.pointer.style;
    p.left = p.top = p.right = p.bottom = '';
    const pb = this.pointer.getBoundingClientRect();
    let left: number;
    let top: number;
    if (side === 'left') {
      left = rect.left - GAP - pb.width;
      top = rect.top + rect.height / 2 - pb.height / 2;
    } else if (side === 'right') {
      left = rect.right + GAP;
      top = rect.top + rect.height / 2 - pb.height / 2;
    } else if (side === 'top') {
      left = rect.left + rect.width / 2 - pb.width / 2;
      top = rect.top - GAP - pb.height;
    } else {
      left = rect.left + rect.width / 2 - pb.width / 2;
      top = rect.bottom + GAP;
    }
    p.left = `${Math.min(Math.max(EDGE, left), Math.max(EDGE, width - pb.width - EDGE))}px`;
    p.top = `${Math.min(Math.max(EDGE, top), Math.max(EDGE, height - pb.height - EDGE))}px`;
  };

  private layoutHidden(hidden: boolean): void {
    if (this.outline) this.outline.style.display = hidden ? 'none' : '';
    if (this.pointer) this.pointer.style.display = hidden ? 'none' : '';
  }
}
