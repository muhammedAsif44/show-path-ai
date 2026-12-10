import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { describe, expect, it } from 'vitest';

import type { Outcome } from '@/lib/disconnect';
import { LeftPage } from '@/routes/LeftPage';

const ID = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';

function renderLeft(state?: { outcome: Outcome; meetingId?: string }) {
  render(
    <MemoryRouter initialEntries={[{ pathname: '/left', state }]}>
      <Routes>
        <Route path="/left" element={<LeftPage />} />
        <Route path="/m/:meetingId" element={<p>Back in the room</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('LeftPage', () => {
  it('says "You left" by default, with no rejoin button', () => {
    renderLeft();
    expect(screen.getByRole('heading')).toHaveTextContent('You left the meeting');
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('says the meeting ended, with no rejoin button', () => {
    renderLeft({ outcome: 'ended', meetingId: ID });
    expect(screen.getByRole('heading')).toHaveTextContent('The meeting has ended');
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('offers to rejoin after a lost connection', async () => {
    renderLeft({ outcome: 'lost', meetingId: ID });
    expect(screen.getByRole('heading')).toHaveTextContent('We lost the connection');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Rejoin meeting' }));
    expect(await screen.findByText('Back in the room')).toBeInTheDocument();
  });

  it('explains a second tab, and offers to rejoin here', () => {
    renderLeft({ outcome: 'elsewhere', meetingId: ID });
    expect(screen.getByRole('heading')).toHaveTextContent('another tab or device');
    expect(screen.getByRole('button', { name: 'Rejoin meeting' })).toBeInTheDocument();
  });

  it('cannot offer a rejoin without knowing the meeting', () => {
    renderLeft({ outcome: 'lost' });
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
