import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import {
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
  useOutletContext,
  useParams,
} from 'react-router-dom';

import { api } from '@/lib/api';
import { isManager, type Me, type Product, type Role } from '@/lib/types';
import { Button, Select } from './ui';

export interface Ctx {
  me: Me;
  productId: string;
}
export const useCtx = (): Ctx => useOutletContext<Ctx>();

const SECTIONS: [path: string, label: string, allowed: (r: Role) => boolean][] = [
  ['presenter', 'Presenter settings', () => true],
  ['documents', 'Documents', () => true],
  ['pages', 'Pages', () => true],
  ['workflows', 'Workflows', () => true],
  ['plans', 'Learning plans', () => true],
  ['teach', 'Teach mode', (r) => r !== 'support'],
  ['test', 'Test the AI', () => true],
  ['share', 'Share', isManager],
  ['booking', 'Booking', (r) => r !== 'editor'],
  ['live', 'Live meetings', (r) => r !== 'editor'],
  ['meetings', 'Meetings', (r) => r !== 'editor'],
  ['insights', 'Insights', () => true],
  ['suggestions', 'Knowledge suggestions', () => true],
];

const link = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 items-center rounded-lg px-3 text-sm ${isActive ? 'bg-white font-semibold text-ink' : 'text-white hover:bg-white/10'}`;

export function Layout() {
  const me = useQuery({ queryKey: ['me'], queryFn: () => api<Me>('/auth/me'), retry: false });
  const products = useQuery({
    queryKey: ['products'],
    queryFn: () => api<Product[]>('/products'),
    enabled: !!me.data,
  });
  const client = useQueryClient();
  const navigate = useNavigate();
  const params = useParams();
  const [menu, setMenu] = useState(false); // phones only
  const { pathname } = useLocation();
  const [seen, setSeen] = useState(pathname);
  if (seen !== pathname) {
    setSeen(pathname);
    setMenu(false); // choosing a screen closes the menu
  }
  if (!me.data)
    return (
      <p role="status" className="p-6">
        {me.error ? me.error.message : 'Loading…'}
      </p>
    );
  const productId = params.productId ?? products.data?.[0]?.id ?? '';

  const signOut = async () => {
    await api('/auth/logout', 'POST').catch(() => undefined);
    client.clear();
    void navigate('/login');
  };

  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <nav
        aria-label="Main"
        className="flex shrink-0 flex-col gap-1 bg-ink p-4 text-white md:sticky md:top-0 md:h-dvh md:w-64 md:overflow-y-auto"
      >
        <div className="flex items-center justify-between md:mb-2">
          <p className="text-lg font-semibold">Showpath</p>
          <Button
            variant="plain"
            className="text-ink md:hidden"
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            Menu
          </Button>
        </div>
        <div className={`${menu ? 'flex' : 'hidden'} flex-1 flex-col gap-1 md:flex`}>
          <NavLink to="/products" className={link}>
            Products
          </NavLink>
          {!!products.data?.length && (
            <div className="my-2 text-white [&_select]:text-ink">
              <Select
                label="Product"
                value={productId}
                onChange={(e) => void navigate(`/p/${e.target.value}/documents`)}
              >
                {products.data.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </div>
          )}
          {productId &&
            SECTIONS.filter(([, , ok]) => ok(me.data.role)).map(([path, label]) => (
              <NavLink key={path} to={`/p/${productId}/${path}`} className={link}>
                {label}
              </NavLink>
            ))}
          {isManager(me.data.role) && (
            <NavLink to="/team" className={link}>
              Team
            </NavLink>
          )}
          <div className="mt-auto pt-4 text-xs text-white/80">
            <p className="mb-2">
              {me.data.name} · {me.data.role}
              <br />
              {me.data.company_name}
            </p>
            <Button variant="plain" className="text-ink" onClick={() => void signOut()}>
              Sign out
            </Button>
          </div>
        </div>
      </nav>
      <main className="w-full max-w-4xl p-4 md:p-8">
        {/* key: switching product must not keep the old form values */}
        <Outlet key={productId} context={{ me: me.data, productId } satisfies Ctx} />
      </main>
    </div>
  );
}
