import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';

import { App } from '@/App';

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe('App routes', () => {
  it('tells visitors without an invite to open their invite link', () => {
    renderAt('/');
    expect(screen.getByRole('heading', { name: 'Open your invite link' })).toBeInTheDocument();
  });

  it('shows a friendly page for unknown addresses', () => {
    renderAt('/something/else');
    expect(screen.getByRole('heading', { name: 'Open your invite link' })).toBeInTheDocument();
  });

  it('asks to reopen the invite when the room has no saved pass', { timeout: 15_000 }, async () => {
    sessionStorage.clear();
    renderAt('/m/6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301');
    // The room code (with LiveKit) loads on demand, so allow extra time the first time.
    const heading = await screen.findByRole(
      'heading',
      { name: 'Open your invite link again' },
      { timeout: 10_000 },
    );
    expect(heading).toBeInTheDocument();
  });

  it('shows the left page', () => {
    renderAt('/left');
    expect(screen.getByRole('heading', { name: 'You left the meeting' })).toBeInTheDocument();
  });
});
