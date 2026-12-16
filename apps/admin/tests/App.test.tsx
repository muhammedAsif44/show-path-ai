import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { App } from '../src/App';
import { lines, problem, workflowForm } from '../src/lib/forms';

describe('App', () => {
  it('shows the sign-in page', async () => {
    vi.stubGlobal('fetch', () => Promise.resolve(Response.json({ google_client_id: '' })));
    history.pushState({}, '', '/login');
    render(<App />);
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
  });
});

describe('forms', () => {
  it('says what is wrong in a task', () => {
    expect(problem(workflowForm, { name: 'x', steps: [] })).toBe('steps: Add at least one step');
    expect(lines(' a \n\n b ')).toEqual(['a', 'b']);
  });
});
