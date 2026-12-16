/** One draft page or task: edit it, then accept or delete it. */
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';

import { Button, ErrorText, Input, Panel, Textarea } from '@/components/ui';
import { api, API_URL } from '@/lib/api';
import type { Draft, DraftData } from '@/lib/types';

export function DraftCard({
  draft,
  base,
  onChange,
}: {
  draft: Draft;
  base: string;
  onChange: () => unknown;
}) {
  const [data, setData] = useState<DraftData>(draft.data);
  const url = `${base}/drafts/${draft.id}`;
  const save = useMutation({
    mutationFn: () => api(url, 'PUT', { status: 'accepted', data }),
    onSuccess: onChange,
  });
  const remove = useMutation({ mutationFn: () => api(url, 'DELETE'), onSuccess: onChange });
  const elements = data.elements ?? [];
  const steps = data.steps ?? [];

  return (
    <Panel>
      <div className="flex flex-col gap-3">
        <p className="text-sm font-semibold">
          {draft.kind === 'page' ? 'Page' : 'Task'}
          {draft.status === 'accepted' && ' · accepted'}
        </p>
        {draft.note && <p className="rounded-lg bg-coral/10 px-3 py-2 text-sm">{draft.note}</p>}
        {draft.has_screenshot && (
          <img
            src={`${API_URL}${url}/screenshot`}
            alt={`Screenshot of ${data.title ?? 'the page'}`}
            className="max-h-56 self-start rounded-lg border border-ink/15"
          />
        )}
        {draft.kind === 'page' ? (
          <>
            <Input
              label="Page title"
              value={data.title ?? ''}
              onChange={(e) => setData({ ...data, title: e.target.value })}
            />
            <p className="text-sm text-ink/70">{data.url_pattern}</p>
            <Textarea
              label="Description"
              value={data.description ?? ''}
              onChange={(e) => setData({ ...data, description: e.target.value })}
            />
            {elements.map((element, i) => (
              <Input
                key={element.name}
                label={`What "${element.name}" does`}
                value={element.purpose}
                onChange={(e) =>
                  setData({
                    ...data,
                    elements: elements.map((old, n) =>
                      n === i ? { ...old, purpose: e.target.value } : old,
                    ),
                  })
                }
              />
            ))}
          </>
        ) : (
          <>
            <Input
              label="Task name"
              value={data.name ?? ''}
              onChange={(e) => setData({ ...data, name: e.target.value })}
            />
            {steps.map((step, i) => (
              <div key={i} className="flex flex-col gap-2 rounded-lg border border-ink/10 p-3">
                <Textarea
                  label={`Step ${i + 1}: click "${step.target.text}" on ${step.page_url}`}
                  value={step.narration.en}
                  onChange={(e) =>
                    setData({
                      ...data,
                      steps: steps.map((old, n) =>
                        n === i
                          ? { ...old, narration: { ...old.narration, en: e.target.value } }
                          : old,
                      ),
                    })
                  }
                />
                <Button
                  variant="danger"
                  disabled={steps.length === 1}
                  onClick={() => setData({ ...data, steps: steps.filter((_, n) => n !== i) })}
                >
                  Remove step {i + 1}
                </Button>
              </div>
            ))}
          </>
        )}
        <ErrorText error={save.error ?? remove.error} />
        <div className="flex gap-2">
          <Button onClick={() => save.mutate()} disabled={save.isPending}>
            Accept
          </Button>
          <Button variant="danger" onClick={() => remove.mutate()} disabled={remove.isPending}>
            Delete draft
          </Button>
        </div>
      </div>
    </Panel>
  );
}
