import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { RatingCard } from '@/room/RatingCard';

describe('RatingCard', () => {
  it('sends the stars and the comment', async () => {
    const onSubmit = vi.fn(async () => {});
    render(<RatingCard onSubmit={onSubmit} onSkip={vi.fn()} />);
    await userEvent.click(screen.getByRole('radio', { name: '4 stars' }));
    await userEvent.type(screen.getByLabelText(/anything to add/i), '  Clear steps ');
    await userEvent.click(screen.getByRole('button', { name: 'Send and leave' }));
    expect(onSubmit).toHaveBeenCalledWith(4, 'Clear steps');
  });

  it('cannot send without stars, and Skip always leaves', async () => {
    const onSubmit = vi.fn(async () => {});
    const onSkip = vi.fn();
    render(<RatingCard onSubmit={onSubmit} onSkip={onSkip} />);
    expect(screen.getByRole('button', { name: 'Send and leave' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Skip' }));
    expect(onSkip).toHaveBeenCalled();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('is a labelled dialog and Escape skips', async () => {
    const onSkip = vi.fn();
    render(<RatingCard onSubmit={vi.fn(async () => {})} onSkip={onSkip} />);
    expect(screen.getByRole('dialog', { name: 'How was your meeting?' })).toBeInTheDocument();
    await userEvent.keyboard('{Escape}');
    expect(onSkip).toHaveBeenCalled();
  });
});
