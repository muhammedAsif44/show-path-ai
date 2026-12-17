import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { StaffPage } from '@/routes/StaffPage';

describe('StaffPage', () => {
  it('asks to use the Join button when opened without a pass', () => {
    window.history.replaceState(null, '', '/staff');
    render(<StaffPage />);
    expect(screen.getByRole('heading', { name: 'Open Join again' })).toBeInTheDocument();
  });
});
