import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { useCtx } from '@/components/Layout';
import { Button, ErrorText, Input, Loaded, Panel, Saved, Textarea, Title } from '@/components/ui';
import { api } from '@/lib/api';
import type { Presenter } from '@/lib/types';

const snippet = (url: string) =>
  `<a href="${url.replaceAll('&', '&amp;')}" style="display:inline-block;padding:12px 20px;border-radius:8px;background:#5B47FB;color:#fff;font-weight:600;text-decoration:none">Book onboarding</a>`;

function Booking({ presenter, productId }: { presenter: Presenter; productId: string }) {
  const [url, setUrl] = useState(presenter.booking_url);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () =>
      api<Presenter>(`/products/${productId}/presenter`, 'PUT', { ...presenter, booking_url: url }),
    onSuccess: (data) => client.setQueryData(['presenter', productId], data),
  });
  return (
    <Panel>
      <div className="flex flex-col gap-3">
        <h2 className="font-semibold">"Book onboarding" button</h2>
        <Input
          label="Your booking page address"
          type="url"
          placeholder="https://"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <ErrorText error={save.error} />
        <Button onClick={() => save.mutate()} disabled={save.isPending}>
          Save address
        </Button>
        <Saved show={save.isSuccess} />
        {presenter.booking_url && (
          <Textarea
            label="Copy this code into your website"
            readOnly
            value={snippet(presenter.booking_url)}
            onFocus={(e) => e.target.select()}
          />
        )}
      </div>
    </Panel>
  );
}

export function Share() {
  const { productId } = useCtx();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const invite = useMutation({
    mutationFn: () =>
      api<{ join_url: string }>(`/products/${productId}/invites`, 'POST', {
        customer_name: name,
        customer_email: email,
      }),
  });
  const presenter = useQuery({
    queryKey: ['presenter', productId],
    queryFn: () => api<Presenter>(`/products/${productId}/presenter`),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    invite.mutate();
  };
  return (
    <>
      <Title text="Share" description="Send meeting links or add a booking button to your site." />
      <Panel>
        <form onSubmit={submit} className="flex flex-col gap-3">
          <h2 className="font-semibold">Personal meeting link</h2>
          <p className="text-sm text-ink/70">
            Each customer gets their own link. Send it to them yourself.
          </p>
          <Input
            label="Customer name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Input
            label="Customer email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <ErrorText error={invite.error} />
          <Button type="submit" disabled={invite.isPending}>
            Create link
          </Button>
          {invite.data && (
            <Input
              label="Meeting link (shown only once)"
              readOnly
              value={invite.data.join_url}
              onFocus={(e) => e.target.select()}
            />
          )}
        </form>
      </Panel>
      <Loaded query={presenter}>{(p) => <Booking presenter={p} productId={productId} />}</Loaded>
    </>
  );
}
