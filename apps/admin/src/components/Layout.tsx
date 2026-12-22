import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Boxes,
  CalendarDays,
  ChartColumn,
  Check,
  ChevronsUpDown,
  ClipboardCheck,
  FileText,
  GraduationCap,
  Lightbulb,
  ListChecks,
  LogOut,
  Menu,
  MousePointer2,
  PanelsTopLeft,
  Radio,
  Route,
  Share2,
  UserRound,
  Users,
  Video,
  X,
  type LucideIcon,
} from 'lucide-react';
import { Dialog, DropdownMenu } from 'radix-ui';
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
import { cn } from '@/lib/cn';
import { isManager, type Me, type Product, type Role } from '@/lib/types';
import { Button } from './ui';

export interface Ctx {
  me: Me;
  productId: string;
}
export const useCtx = (): Ctx => useOutletContext<Ctx>();

type Item = [path: string, label: string, icon: LucideIcon, allowed: (r: Role) => boolean];
const all = () => true;

/** The pages of one product, in the order a company sets Maya up. Role rules as before. */
const GROUPS: [group: string, items: Item[]][] = [
  [
    'Set up Maya',
    [
      ['presenter', 'Presenter settings', UserRound, all],
      ['teach', 'Teach mode', GraduationCap, (r) => r !== 'support'],
      ['test', 'Test the AI', ClipboardCheck, all],
    ],
  ],
  [
    'Knowledge',
    [
      ['documents', 'Documents', FileText, all],
      ['pages', 'Pages', PanelsTopLeft, all],
      ['workflows', 'Workflows', Route, all],
      ['plans', 'Learning plans', ListChecks, all],
      ['suggestions', 'Knowledge suggestions', Lightbulb, all],
    ],
  ],
  [
    'Customers',
    [
      ['share', 'Share', Share2, isManager],
      ['booking', 'Booking', CalendarDays, (r) => r !== 'editor'],
      ['live', 'Live meetings', Radio, (r) => r !== 'editor'],
      ['meetings', 'Meetings', Video, (r) => r !== 'editor'],
    ],
  ],
  ['Results', [['insights', 'Insights', ChartColumn, all]]],
];

const ROLE_NAMES: Record<Role, string> = {
  owner: 'Owner',
  admin: 'Admin',
  editor: 'Editor',
  support: 'Support',
};

/** One menu link. The active one gets the coral pointer, the same arrow Maya shows customers. */
function Link({ to, label, icon: Icon }: { to: string; label: string; icon: LucideIcon }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn(
          'group relative flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary motion-reduce:transition-none md:min-h-10',
          isActive
            ? 'bg-primary-soft font-medium text-ink'
            : 'text-ink/80 hover:bg-ink/5 hover:text-ink',
        )
      }
    >
      {({ isActive }) => (
        <>
          {isActive && (
            <MousePointer2
              aria-hidden
              className="absolute top-1/2 -left-2.5 size-4 -translate-y-1/2 rotate-[135deg] fill-coral text-coral"
            />
          )}
          <Icon
            aria-hidden
            className={cn(
              'size-[1.125rem] shrink-0',
              isActive ? 'text-primary' : 'text-muted group-hover:text-ink',
            )}
          />
          <span className="truncate">{label}</span>
        </>
      )}
    </NavLink>
  );
}

function Brand() {
  return (
    <div className="flex items-center gap-2.5">
      <span className="grid size-8 place-items-center rounded-lg bg-ink text-white">
        <MousePointer2 aria-hidden className="size-4 fill-coral text-coral" />
      </span>
      <span className="text-base font-semibold tracking-[-0.01em]">Showpath</span>
    </div>
  );
}

function ProductSwitcher({ products, productId }: { products: Product[]; productId: string }) {
  const navigate = useNavigate();
  const current = products.find((p) => p.id === productId) ?? products[0];
  if (!current) return null;
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          type="button"
          className="flex min-h-12 w-full cursor-pointer items-center gap-3 rounded-xl border border-line bg-canvas px-3 text-left text-sm transition-colors hover:border-field/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary motion-reduce:transition-none"
        >
          <span
            aria-hidden
            className="grid size-7 shrink-0 place-items-center rounded-md bg-primary text-xs font-semibold text-white"
          >
            {current.name.slice(0, 1).toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <span className="sr-only">Product: </span>
            <span className="block truncate font-medium" title={current.name}>
              {current.name}
            </span>
          </span>
          <ChevronsUpDown aria-hidden className="size-4 shrink-0 text-muted" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="start"
          sideOffset={6}
          className="z-50 max-h-80 w-[var(--radix-dropdown-menu-trigger-width)] min-w-56 overflow-y-auto rounded-xl border border-line bg-surface p-1.5 shadow-pop data-[state=open]:animate-pop-in motion-reduce:animate-none"
        >
          <DropdownMenu.Label className="px-2.5 py-1.5 text-xs text-muted">
            Switch product
          </DropdownMenu.Label>
          <DropdownMenu.RadioGroup
            value={current.id}
            onValueChange={(id) => void navigate(`/p/${id}/documents`)}
          >
            {products.map((p) => (
              <DropdownMenu.RadioItem
                key={p.id}
                value={p.id}
                className="flex min-h-10 cursor-pointer items-center gap-2 rounded-lg px-2.5 text-sm outline-none select-none data-[highlighted]:bg-primary-soft"
              >
                <span className="min-w-0 flex-1 truncate">{p.name}</span>
                <DropdownMenu.ItemIndicator>
                  <Check aria-hidden className="size-4 text-primary" />
                </DropdownMenu.ItemIndicator>
              </DropdownMenu.RadioItem>
            ))}
          </DropdownMenu.RadioGroup>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function Sidebar({
  me,
  products,
  productId,
  onSignOut,
}: {
  me: Me;
  products: Product[];
  productId: string;
  onSignOut: () => void;
}) {
  return (
    <div className="flex h-full flex-col">
      <div className="hidden px-5 pt-5 pb-4 md:block">
        <Brand />
      </div>
      {productId && (
        <div className="px-3 pb-2 max-md:pt-4">
          <ProductSwitcher products={products} productId={productId} />
        </div>
      )}
      <nav aria-label="Main" className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-3">
        {productId &&
          GROUPS.map(([group, items]) => {
            const visible = items.filter(([, , , ok]) => ok(me.role));
            if (!visible.length) return null;
            return (
              <div key={group}>
                <p className="mb-1 px-3 text-xs font-medium text-muted">{group}</p>
                <div className="flex flex-col gap-0.5">
                  {visible.map(([path, label, icon]) => (
                    <Link key={path} to={`/p/${productId}/${path}`} label={label} icon={icon} />
                  ))}
                </div>
              </div>
            );
          })}
        <div className="mt-auto flex flex-col gap-0.5 border-t border-line pt-3">
          <Link to="/products" label="Products" icon={Boxes} />
          {isManager(me.role) && <Link to="/team" label="Team" icon={Users} />}
        </div>
      </nav>
      <div className="flex items-center gap-3 border-t border-line px-4 py-3">
        <span
          aria-hidden
          className="grid size-9 shrink-0 place-items-center rounded-full bg-ink text-sm font-semibold text-white"
        >
          {me.name.slice(0, 1).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1 text-sm">
          <p className="truncate font-medium" title={me.name}>
            {me.name}
          </p>
          <p className="truncate text-xs text-muted" title={me.company_name}>
            {ROLE_NAMES[me.role]} at {me.company_name}
          </p>
        </div>
        <Button variant="ghost" size="sm" className="px-2" title="Sign out" onClick={onSignOut}>
          <LogOut aria-hidden />
          <span className="sr-only">Sign out</span>
        </Button>
      </div>
    </div>
  );
}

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
      <p role="status" className="p-6 text-sm text-muted">
        {me.error ? me.error.message : 'Loading…'}
      </p>
    );
  const productId = params.productId ?? products.data?.[0]?.id ?? '';

  const signOut = async () => {
    await api('/auth/logout', 'POST').catch(() => undefined);
    client.clear();
    void navigate('/login');
  };
  const sidebar = (
    <Sidebar
      me={me.data}
      products={products.data ?? []}
      productId={productId}
      onSignOut={() => void signOut()}
    />
  );

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[17rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh border-r border-line bg-surface md:block">
        {sidebar}
      </aside>
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-surface/95 px-4 backdrop-blur md:hidden">
        <Brand />
        <Dialog.Root open={menu} onOpenChange={setMenu}>
          <Dialog.Trigger asChild>
            <Button variant="plain" size="sm">
              <Menu aria-hidden />
              Menu
            </Button>
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/40 data-[state=open]:animate-fade-in motion-reduce:animate-none" />
            <Dialog.Content className="fixed inset-y-0 left-0 z-50 w-[min(18rem,88vw)] bg-surface shadow-pop focus:outline-none data-[state=open]:animate-slide-in motion-reduce:animate-none">
              <Dialog.Title className="sr-only">Menu</Dialog.Title>
              <Dialog.Description className="sr-only">Pages of the admin panel</Dialog.Description>
              <Dialog.Close asChild>
                <Button variant="ghost" size="sm" className="absolute top-3 right-3 px-2">
                  <X aria-hidden />
                  <span className="sr-only">Close menu</span>
                </Button>
              </Dialog.Close>
              <div className="h-full pt-10">{sidebar}</div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </header>
      <main className="mx-auto w-full max-w-6xl px-4 py-6 md:px-10 md:py-10">
        {/* key: switching product must not keep the old form values */}
        <Outlet key={productId} context={{ me: me.data, productId } satisfies Ctx} />
      </main>
    </div>
  );
}
