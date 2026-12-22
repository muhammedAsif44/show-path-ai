import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { MousePointer2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import { Button, ErrorText, Input } from '@/components/ui';
import { api } from '@/lib/api';
import { acceptForm, loginForm, problem } from '@/lib/forms';
import type { Me } from '@/lib/types';

interface GoogleId {
  initialize(options: { client_id: string; callback: (r: { credential: string }) => void }): void;
  renderButton(parent: HTMLElement, options: { theme: string; size: string; width: number }): void;
}
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

function useSignIn() {
  const client = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body: unknown }) => api<Me>(path, 'POST', body),
    onSuccess: (me) => {
      client.clear();
      client.setQueryData(['me'], me);
      void navigate('/products');
    },
  });
}

function GoogleButton({ clientId, onToken }: { clientId: string; onToken: (t: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const callback = useRef(onToken);
  useEffect(() => {
    callback.current = onToken;
  });
  useEffect(() => {
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.onload = () => {
      const id = window.google?.accounts.id;
      if (!id || !box.current) return;
      id.initialize({ client_id: clientId, callback: (r) => callback.current(r.credential) });
      id.renderButton(box.current, { theme: 'outline', size: 'large', width: 320 });
    };
    document.head.append(script);
    return () => script.remove();
  }, [clientId]);
  return <div ref={box} />;
}

const Logo = ({ dark = false }: { dark?: boolean }) => (
  <div className="flex items-center gap-2.5">
    <span
      className={`grid size-8 place-items-center rounded-lg ${dark ? 'bg-white/10' : 'bg-ink'}`}
    >
      <MousePointer2 aria-hidden className="size-4 fill-coral text-coral" />
    </span>
    <span className="font-semibold tracking-[-0.01em]">Showpath</span>
  </div>
);

/** Sign-in frame: on wide screens a dark panel shows what Showpath does (the arrow on a button). */
const Box = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
    <aside className="hidden flex-col justify-between bg-ink p-12 text-white lg:flex">
      <Logo dark />
      <div>
        <div aria-hidden className="relative inline-block">
          <span className="inline-flex min-h-11 items-center rounded-lg bg-primary px-5 text-sm font-medium">
            New booking
          </span>
          <MousePointer2 className="absolute -right-7 -bottom-7 size-9 fill-coral text-coral" />
        </div>
        <p className="mt-14 max-w-sm text-2xl leading-snug font-semibold">
          Maya shows your customers where to click, on their own screen.
        </p>
        <p className="mt-3 max-w-sm text-sm text-white/70">
          Teach her your product here. She runs the onboarding meetings.
        </p>
      </div>
      <p className="text-xs text-white/60">Point only: Maya never clicks for the customer.</p>
    </aside>
    <main className="flex flex-col justify-center p-6">
      <div className="mx-auto w-full max-w-sm">
        <div className="mb-10 lg:hidden">
          <Logo />
        </div>
        <h1 className="text-[1.75rem] leading-tight font-semibold tracking-[-0.01em]">{title}</h1>
        <p className="mt-1.5 mb-7 text-sm text-muted">Showpath admin</p>
        <div className="flex flex-col gap-4">{children}</div>
      </div>
    </main>
  </div>
);

export function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [invalid, setInvalid] = useState<string | null>(null);
  const signIn = useSignIn();
  const config = useQuery({
    queryKey: ['auth-config'],
    queryFn: () => api<{ google_client_id: string }>('/auth/config'),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const bad = problem(loginForm, { email, password });
    setInvalid(bad);
    if (!bad) signIn.mutate({ path: '/auth/login', body: { email, password } });
  };
  return (
    <Box title="Sign in">
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        <Input
          label="Email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Input
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <ErrorText error={invalid ?? signIn.error} />
        <Button type="submit" disabled={signIn.isPending}>
          {signIn.isPending ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
      {config.data?.google_client_id && (
        <GoogleButton
          clientId={config.data.google_client_id}
          onToken={(credential) => signIn.mutate({ path: '/auth/google', body: { credential } })}
        />
      )}
    </Box>
  );
}

export function AcceptInvite() {
  const code = location.hash.slice(1); // after "#": never sent to a server log
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [invalid, setInvalid] = useState<string | null>(null);
  const signIn = useSignIn();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const bad = problem(acceptForm, { name, password });
    setInvalid(bad);
    if (!bad) signIn.mutate({ path: '/auth/accept-invite', body: { code, name, password } });
  };
  return (
    <Box title="Join your team">
      <form onSubmit={submit} noValidate className="flex flex-col gap-3">
        <Input
          label="Your name"
          autoComplete="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Input
          label="Password"
          type="password"
          autoComplete="new-password"
          hint="At least 10 characters. Already have an account? Use its password."
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <ErrorText error={invalid ?? signIn.error} />
        <Button type="submit" disabled={signIn.isPending}>
          Join
        </Button>
      </form>
    </Box>
  );
}
