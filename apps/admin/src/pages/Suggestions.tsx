import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useCtx } from '@/components/Layout';
import { Button, Empty, ErrorText, Loaded, Panel, Select, Textarea, Title } from '@/components/ui';
import { api } from '@/lib/api';
import { canEditKnowledge, type Suggestion } from '@/lib/types';

type State = Suggestion['status'];
const HINT: Record<State, string> = {
  pending: 'Use "Add to knowledge" on a team answer in a meeting transcript.',
  approved: 'Approved answers are part of the AI knowledge.',
  rejected: 'Nothing was rejected.',
};

function Row({
  item,
  productId,
  review,
}: {
  item: Suggestion;
  productId: string;
  review: boolean;
}) {
  const client = useQueryClient();
  const [question, setQuestion] = useState(item.question);
  const [answer, setAnswer] = useState(item.answer);
  const base = `/products/${productId}/suggestions/${item.id}`;
  const refresh = () => client.invalidateQueries({ queryKey: ['suggestions', productId] });
  const act = useMutation({
    mutationFn: async (action: 'approve' | 'reject') => {
      const changed = question !== item.question || answer !== item.answer;
      if (changed && action === 'approve') await api(base, 'PUT', { question, answer });
      return api<Suggestion>(`${base}/${action}`, 'POST');
    },
    onSuccess: refresh,
  });
  return (
    <Panel>
      {review && item.status === 'pending' ? (
        <div className="flex flex-col gap-3">
          <Textarea
            label="Customer question"
            rows={2}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <Textarea
            label="Answer the AI will learn"
            rows={4}
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
          />
        </div>
      ) : (
        <>
          <p className="font-medium">{item.question}</p>
          <p className="mt-1 whitespace-pre-wrap">{item.answer}</p>
        </>
      )}
      <p className="mt-2 text-xs text-ink/70">
        Suggested {new Date(item.created_at).toLocaleString()}
      </p>
      <ErrorText error={act.error} />
      {review && (
        <div className="mt-3 flex flex-wrap gap-2">
          {item.status !== 'approved' && (
            <Button disabled={act.isPending} onClick={() => act.mutate('approve')}>
              Approve: add to knowledge
            </Button>
          )}
          {item.status !== 'rejected' && (
            <Button variant="danger" disabled={act.isPending} onClick={() => act.mutate('reject')}>
              {item.status === 'approved' ? 'Remove from knowledge' : 'Reject'}
            </Button>
          )}
        </div>
      )}
    </Panel>
  );
}

/** Team answers someone wants the AI to learn. Editors approve; then the AI search finds them. */
export function Suggestions() {
  const { productId, me } = useCtx();
  const [state, setState] = useState<State>('pending');
  const query = useQuery({
    queryKey: ['suggestions', productId, state],
    queryFn: () => api<Suggestion[]>(`/products/${productId}/suggestions?state=${state}`),
  });
  const review = canEditKnowledge(me.role);
  return (
    <>
      <Title
        text="Knowledge suggestions"
        description="Answers from your team, waiting to become knowledge."
      >
        <p className="text-sm text-ink/70">
          {review
            ? 'Check each answer, fix the words if needed, then approve it.'
            : 'An editor reviews these before the AI uses them.'}
        </p>
      </Title>
      <div className="mb-4 max-w-56">
        <Select label="Show" value={state} onChange={(e) => setState(e.target.value as State)}>
          <option value="pending">Waiting for review</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </Select>
      </div>
      <Loaded query={query}>
        {(items) =>
          items.length === 0 ? (
            <Empty title="Nothing here" hint={HINT[state]} />
          ) : (
            items.map((item) => (
              <Row key={item.id} item={item} productId={productId} review={review} />
            ))
          )
        }
      </Loaded>
    </>
  );
}
