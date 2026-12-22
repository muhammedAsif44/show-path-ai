import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useCtx } from '@/components/Layout';
import {
  Button,
  Badge,
  ConfirmButton,
  Empty,
  ErrorText,
  Input,
  Loaded,
  Panel,
  Title,
} from '@/components/ui';
import { api, fileForm } from '@/lib/api';
import { canEditKnowledge, type Doc } from '@/lib/types';

/** Colour of each document status: ready is done, failed needs action, the rest are waiting. */
const DOC_TONE: Record<Doc['status'], 'success' | 'danger' | 'warning'> = {
  ready: 'success',
  failed: 'danger',
  uploaded: 'warning',
  processing: 'warning',
};

export function Documents() {
  const { me, productId } = useCtx();
  const base = `/products/${productId}/documents`;
  const key = ['documents', productId];
  const client = useQueryClient();
  const query = useQuery({
    queryKey: key,
    queryFn: () => api<Doc[]>(base),
    // Keep asking while a file is still being processed.
    refetchInterval: (q) =>
      q.state.data?.some((d) => d.status === 'uploaded' || d.status === 'processing')
        ? 2000
        : false,
  });
  const act = useMutation({
    mutationFn: ([path, method, body]: [string, string, FormData?]) => api(path, method, body),
    onSettled: () => client.invalidateQueries({ queryKey: key }),
  });
  const edit = canEditKnowledge(me.role);
  return (
    <>
      <Title text="Documents" description="Help articles Maya reads to answer questions." />
      {edit && (
        <Panel>
          <Input
            label="Upload a help article"
            hint="PDF, Word (.docx), HTML or Markdown"
            type="file"
            accept=".pdf,.docx,.html,.htm,.md,.markdown"
            disabled={act.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) act.mutate([base, 'POST', fileForm(file)]);
              e.target.value = '';
            }}
          />
        </Panel>
      )}
      <ErrorText error={act.error} />
      <Loaded query={query}>
        {(docs) =>
          docs.length === 0 ? (
            <Empty title="No documents yet" hint="Upload your first help article." />
          ) : (
            <ul>
              {docs.map((d) => (
                <li key={d.id}>
                  <Panel>
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="mr-auto">
                        <p className="font-medium">{d.filename}</p>
                        <p className="mt-1 flex items-center gap-2 text-sm text-muted">
                          <Badge tone={DOC_TONE[d.status]}>{d.status}</Badge>
                          {Math.ceil(d.size_bytes / 1024)} KB
                        </p>
                        <ErrorText error={d.error} />
                      </div>
                      {edit && (
                        <>
                          <Button
                            variant="plain"
                            onClick={() => act.mutate([`${base}/${d.id}/reprocess`, 'POST'])}
                          >
                            Re-process
                          </Button>
                          <ConfirmButton
                            label="Delete"
                            title={`Delete ${d.filename}?`}
                            description="Maya stops using this article. This cannot be undone."
                            onConfirm={() => act.mutate([`${base}/${d.id}`, 'DELETE'])}
                          />
                        </>
                      )}
                    </div>
                  </Panel>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </>
  );
}
