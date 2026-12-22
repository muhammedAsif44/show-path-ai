import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { DraftCard } from '@/components/DraftCard';
import { useCtx } from '@/components/Layout';
import { Button, Empty, ErrorText, Input, Loaded, Panel, Title } from '@/components/ui';
import { api } from '@/lib/api';
import type { Draft, TeachSession } from '@/lib/types';

export function Teach() {
  const { productId } = useCtx();
  const base = `/products/${productId}`;
  const client = useQueryClient();
  const sessions = useQuery({
    queryKey: ['teach', productId],
    queryFn: () => api<TeachSession[]>(`${base}/teach`),
    refetchInterval: (q) =>
      q.state.data?.some((s) => s.build_status === 'building') ? 3000 : false,
  });
  const building = sessions.data?.some((s) => s.build_status === 'building') ?? false;
  const drafts = useQuery({
    // "building" in the key: the drafts are read again when a build ends.
    queryKey: ['drafts', productId, building],
    queryFn: () => api<Draft[]>(`${base}/drafts`),
  });
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['drafts', productId] }),
      client.invalidateQueries({ queryKey: ['teach', productId] }),
    ]);
  const start = useMutation({
    mutationFn: () => api<{ join_url: string }>(`${base}/teach`, 'POST'),
  });
  const build = useMutation({
    mutationFn: (id: string) => api(`${base}/teach/${id}/build`, 'POST'),
    onSettled: refresh,
  });
  const publish = useMutation({
    mutationFn: () =>
      api<{ pages: number; workflows: number; skipped: string[] }>(`${base}/publish`, 'POST'),
    onSettled: async () => {
      await refresh();
      await client.invalidateQueries({ queryKey: ['pages', productId] });
      await client.invalidateQueries({ queryKey: ['workflows', productId] });
    },
  });
  const accepted = drafts.data?.filter((d) => d.status === 'accepted').length ?? 0;

  return (
    <>
      <Title
        text="Teach mode"
        description="Show and explain your product once. AI writes the drafts."
      >
        <Button onClick={() => start.mutate()} disabled={start.isPending}>
          Start teach session
        </Button>
      </Title>
      <Panel>
        <ol className="list-decimal pl-5 text-sm">
          <li>Start a session and open the link.</li>
          <li>Connect the Showpath Helper, then share your product. Use demo data only.</li>
          <li>Use the product and say what you are doing. Press Leave when done.</li>
          <li>Come back here, check the drafts, accept the good ones and publish.</li>
        </ol>
        <ErrorText error={start.error} />
        {start.data && (
          <div className="mt-3">
            <Input
              label="Your teach link (shown only once)"
              readOnly
              value={start.data.join_url}
              onFocus={(e) => e.target.select()}
            />
          </div>
        )}
      </Panel>

      <h2 className="mb-2 font-semibold">Sessions</h2>
      <ErrorText error={build.error} />
      <Loaded query={sessions}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty title="No teach sessions yet" hint="Start your first one above." />
          ) : (
            rows.map((s) => (
              <Panel key={s.meeting_id}>
                <div className="flex flex-wrap items-center gap-3">
                  <p className="mr-auto text-sm">
                    {new Date(s.created_at).toLocaleString()} · {s.expert} · {s.events} things
                    recorded · <strong>{s.build_status || 'not built'}</strong>
                  </p>
                  <Button
                    variant="plain"
                    disabled={!s.events || s.build_status === 'building'}
                    onClick={() => build.mutate(s.meeting_id)}
                  >
                    Build drafts
                  </Button>
                </div>
                <ErrorText error={s.build_error} />
              </Panel>
            ))
          )
        }
      </Loaded>

      <div className="mb-2 mt-6 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Review drafts</h2>
        <Button onClick={() => publish.mutate()} disabled={!accepted || publish.isPending}>
          Publish {accepted} accepted
        </Button>
      </div>
      <ErrorText error={publish.error} />
      {publish.data && (
        <p role="status" className="mb-2 text-sm">
          Published {publish.data.pages} pages and {publish.data.workflows} tasks.{' '}
          {publish.data.skipped.join('. ')}
        </p>
      )}
      <Loaded query={drafts}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty title="No drafts" hint="Drafts appear after a teach session is built." />
          ) : (
            rows.map((d) => <DraftCard key={d.id} draft={d} base={base} onChange={refresh} />)
          )
        }
      </Loaded>
    </>
  );
}
