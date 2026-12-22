import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { Layout } from '../src/components/Layout';
import type { Product, Role } from '../src/lib/types';

const orvyn: Product = {
  id: 'p1',
  name: 'Orvyn PMS',
  slug: 'orvynpms',
  domains: [],
  has_logo: false,
  is_live: true,
};

function setup(role: Role, products: Product[]) {
  vi.stubGlobal('fetch', (url: string) => {
    if (String(url).endsWith('/auth/me'))
      return Promise.resolve(
        Response.json({ email: 'a@example.com', name: 'Asif', role, company_name: 'Azura' }),
      );
    if (String(url).endsWith('/products')) return Promise.resolve(Response.json(products));
    return Promise.resolve(Response.json({}));
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/products']}>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/products" element={<p>products page</p>} />
            <Route path="/p/:productId/*" element={<p>product page</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('Layout', () => {
  it('groups the pages and keeps their names', async () => {
    setup('owner', [orvyn]);
    expect(await screen.findByRole('link', { name: 'Workflows' })).toBeInTheDocument();
    for (const group of ['Set up Maya', 'Knowledge', 'Customers', 'Results'])
      expect(screen.getAllByText(group).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('link', { name: 'Team' }).length).toBeGreaterThan(0);
  });

  it('editor does not see customer pages', async () => {
    setup('editor', [orvyn]);
    expect(await screen.findByRole('link', { name: 'Workflows' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Teach mode' })).toBeInTheDocument();
    for (const name of ['Share', 'Booking', 'Live meetings', 'Meetings', 'Team'])
      expect(screen.queryByRole('link', { name })).not.toBeInTheDocument();
  });

  it('support does not see Teach mode', async () => {
    setup('support', [orvyn]);
    expect(await screen.findByRole('link', { name: 'Live meetings' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Teach mode' })).not.toBeInTheDocument();
  });

  it('with no products shows only Products', async () => {
    setup('owner', []);
    expect(await screen.findByRole('link', { name: 'Products' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Documents' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Product:/ })).not.toBeInTheDocument();
  });

  it('phone menu closes after choosing a page', async () => {
    const user = userEvent.setup();
    setup('owner', [orvyn]);
    await user.click(await screen.findByRole('button', { name: 'Menu' }));
    const drawer = await screen.findByRole('dialog');
    await user.click(within(drawer).getByRole('link', { name: 'Workflows' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByText('product page')).toBeInTheDocument();
  });
});
