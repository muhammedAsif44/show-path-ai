import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { useCtx } from '@/components/Layout';
import { TranscriptView } from '@/components/TranscriptView';
import { Badge, Button, Empty, Loaded, Panel, Title } from '@/components/ui';
import { api } from '@/lib/api';
import type { Meeting } from '@/lib/types';

export function Meetings() {
  const { productId } = useCtx();
  const [open, setOpen] = useState<string | null>(null);
  const query = useQuery({
    queryKey: ['meetings', productId],
    queryFn: () => api<Meeting[]>(`/products/${productId}/meetings`),
  });
  return (
    <>
      <Title text="Meetings" description="Past meetings with transcripts, length and cost." />
      <Loaded query={query}>
        {(meetings) =>
          meetings.length === 0 ? (
            <Empty title="No meetings yet" hint="Meetings appear here after a customer joins." />
          ) : (
            meetings.map((m) => (
              <Panel key={m.id}>
                <div className="flex flex-wrap items-center gap-2">
                  <p className="font-medium">{m.customer_name}</p>
                  <Badge tone={m.status === 'ended' ? 'neutral' : 'success'}>{m.status}</Badge>
                </div>
                <p className="mt-1 text-sm text-muted">
                  {new Date(m.created_at).toLocaleString()}, {m.language.toUpperCase()},{' '}
                  {m.role ?? 'no role'}
                </p>
                {m.usage && (
                  <p className="text-sm text-ink/70">
                    {Object.entries(m.usage)
                      .map(([name, value]) => `${name.replaceAll('_', ' ')}: ${value}`)
                      .join(', ')}
                  </p>
                )}
                <Button
                  variant="plain"
                  className="mt-2"
                  aria-expanded={open === m.id}
                  onClick={() => setOpen(open === m.id ? null : m.id)}
                >
                  {open === m.id ? 'Hide transcript' : 'Show transcript'}
                </Button>
                {open === m.id && <TranscriptView productId={productId} meetingId={m.id} />}
              </Panel>
            ))
          )
        }
      </Loaded>
    </>
  );
}
