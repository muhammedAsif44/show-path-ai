/**
 * The popup: opens when the user clicks the Showpath Helper icon.
 * Shows three checks and, when needed, the "Allow" button. Chrome only shows its permission
 * question after a real click on one of OUR pages, which is why the button lives here.
 */
import { PopupStateSchema, type PopupState } from '../shared/internal';

const $ = <T extends HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Missing #${id}`);
  return el as T;
};

function setRow(id: string, ok: boolean): void {
  const row = $(id);
  row.classList.toggle('ok', ok);
  const sr = row.querySelector('.sr');
  if (sr) sr.textContent = ok ? ' (yes)' : ' (not yet)';
}

function render(view: PopupState): void {
  const { state, connected, domain, pattern } = view;
  setRow('row-connected', connected && state.active);
  setRow('row-permitted', state.permitted);
  setRow('row-tab', state.product_tab_found);

  $('summary').textContent = !state.active
    ? 'No meeting is active. Join a Showpath meeting and press "Connect Helper".'
    : !state.permitted
      ? `Allow the Helper on ${domain ?? 'the product site'} so Maya can point at buttons.`
      : !state.product_tab_found
        ? `Open ${domain ?? 'the product'} in a tab and share that tab in the meeting.`
        : 'Ready. Maya can point at things on your screen.';

  const allow = $<HTMLButtonElement>('allow');
  allow.hidden = !(state.active && !state.permitted && pattern);
  allow.textContent = `Allow on ${domain ?? 'this site'}`;
  allow.dataset.pattern = pattern ?? '';
}

async function refresh(): Promise<void> {
  const answer: unknown = await chrome.runtime.sendMessage({ kind: 'popup.get_state' });
  const parsed = PopupStateSchema.safeParse(answer);
  if (parsed.success) render(parsed.data);
}

$<HTMLButtonElement>('allow').addEventListener('click', async (event) => {
  const button = event.currentTarget as HTMLButtonElement;
  const pattern = button.dataset.pattern;
  if (!pattern) return;
  const error = $('error');
  error.hidden = true;
  button.disabled = true;
  try {
    // One site only: exactly the product domain from the meeting, never "all websites".
    const granted = await chrome.permissions.request({ origins: [pattern] });
    if (!granted) {
      error.textContent = 'Permission was not given, so the arrow cannot be shown.';
      error.hidden = false;
    }
  } catch {
    error.textContent = 'Chrome could not ask for permission. Try again.';
    error.hidden = false;
  } finally {
    button.disabled = false;
    await refresh();
  }
});

void refresh();
setInterval(() => void refresh(), 1500);
