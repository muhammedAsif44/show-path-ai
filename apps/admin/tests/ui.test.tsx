import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { Badge, ConfirmButton, Title } from '../src/components/ui';

describe('ConfirmButton', () => {
  it('deletes only after confirming', async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    render(
      <ConfirmButton
        label="Delete"
        title='Delete task "Cancel booking"?'
        description="This cannot be undone."
        onConfirm={onConfirm}
      />,
    );
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    expect(
      await screen.findByRole('alertdialog', { name: 'Delete task "Cancel booking"?' }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onConfirm).not.toHaveBeenCalled();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await user.keyboard('{Escape}');
    expect(onConfirm).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Delete' }));
    const dialog = await screen.findByRole('alertdialog');
    await user.click(
      Array.from(dialog.querySelectorAll('button')).find((b) => b.textContent === 'Delete')!,
    );
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});

describe('Title', () => {
  it('shows the page name and what the page is for', () => {
    render(<Title text="Workflows" description="Step-by-step tasks." />);
    expect(screen.getByRole('heading', { level: 1, name: 'Workflows' })).toBeInTheDocument();
    expect(screen.getByText('Step-by-step tasks.')).toBeInTheDocument();
  });
});

describe('Badge', () => {
  it('shows its text', () => {
    render(<Badge tone="success">Live</Badge>);
    expect(screen.getByText('Live')).toBeInTheDocument();
  });
});
