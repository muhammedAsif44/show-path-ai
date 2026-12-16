import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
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

const Box = ({ title, children }: { title: string; children: ReactNode }) => (
  <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-4 p-6">
    <p className="text-sm font-semibold text-primary">Showpath Admin</p>
    <h1 className="text-2xl font-semibold">{title}</h1>
    {children}
  </main>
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
      <form onSubmit={submit} noValidate className="flex flex-col gap-3">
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
