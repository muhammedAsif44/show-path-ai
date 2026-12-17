import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { api } from '@/lib/api';
import type { Suggestion, Transcript, TranscriptLine } from '@/lib/types';
import { Button, ErrorText, Loaded, Textarea } from './ui';

const WHO: Record<TranscriptLine['speaker'], string> = {
  customer: 'Customer',
  presenter: 'AI',
  staff: 'Team',
};

/** The question a staff answer replies to: the customer's last line before it. */
function questionBefore(lines: TranscriptLine[], index: number): string {
  for (let i = index - 1; i >= 0; i -= 1) {
    if (lines[i]?.speaker === 'customer') return lines[i]?.text ?? '';
  }
  return '';
}

function AddToKnowledge({
  productId,
  meetingId,
  question,
  answer,
  onClose,
}: {
  productId: string;
  meetingId: string;
  question: string;
  answer: string;
  onClose: () => void;
}) {
  const [q, setQ] = useState(question);
  const [a, setA] = useState(answer);
  const send = useMutation({
    mutationFn: () =>
      api<Suggestion>(`/products/${productId}/suggestions`, 'POST', {
        meeting_id: meetingId,
        question: q,
        answer: a,
      }),
  });
  if (send.isSuccess) {
    return (
      <p role="status" className="mt-2 text-sm text-[#0a7357]">
        Sent for review. It becomes AI knowledge after an editor approves it.
      </p>
    );
  }
  return (
    <form
      className="mt-2 flex flex-col gap-3 rounded-lg border border-ink/15 bg-white p-3"
      onSubmit={(e) => {
        e.preventDefault();
        send.mutate();
      }}
    >
      <Textarea
        label="Customer question"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        rows={2}
      />
      <Textarea
        label="Answer for the AI to learn"
        value={a}
        onChange={(e) => setA(e.target.value)}
        rows={3}
      />
      <ErrorText error={send.error} />
      <div className="flex gap-2">
        <Button
          type="submit"
          disabled={send.isPending || q.trim().length < 3 || a.trim().length < 3}
        >
          Send for review
        </Button>
        <Button variant="plain" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** The text of one meeting. A team member's line can be turned into a knowledge suggestion. */
export function TranscriptView({ productId, meetingId }: { productId: string; meetingId: string }) {
  const query = useQuery({
    queryKey: ['transcript', meetingId],
    queryFn: () => api<Transcript>(`/products/${productId}/meetings/${meetingId}/transcript`),
  });
  const [adding, setAdding] = useState<string | null>(null);
  return (
    <Loaded query={query}>
      {(t) =>
        t.lines.length === 0 ? (
          <p className="mt-2 text-sm text-ink/70">
            {t.retention_days === 0
              ? 'Transcripts are turned off for your company (Team page).'
              : 'No transcript for this meeting (or it was older than the keep time).'}
          </p>
        ) : (
          <ol
            className="mt-3 space-y-3"
            aria-label={`Transcript of the meeting with ${t.customer_name}`}
          >
            {t.lines.map((line, index) => (
              <li
                key={line.id}
                className={`border-l-4 pl-3 ${
                  line.speaker === 'staff'
                    ? 'border-mint'
                    : line.speaker === 'presenter'
                      ? 'border-primary'
                      : 'border-ink/25'
                }`}
              >
                <p className="text-xs text-ink/70">
                  <span className="font-semibold text-ink">
                    {line.speaker_name || WHO[line.speaker]}
                  </span>{' '}
                  ({WHO[line.speaker]}) · {new Date(line.spoken_at).toLocaleTimeString()}
                </p>
                <p className="whitespace-pre-wrap break-words">{line.text}</p>
                {line.speaker === 'staff' &&
                  (adding === line.id ? (
                    <AddToKnowledge
                      productId={productId}
                      meetingId={meetingId}
                      question={questionBefore(t.lines, index)}
                      answer={line.text}
                      onClose={() => setAdding(null)}
                    />
                  ) : (
                    <Button variant="plain" className="mt-1" onClick={() => setAdding(line.id)}>
                      Add to knowledge
                    </Button>
                  ))}
              </li>
            ))}
          </ol>
        )
      }
    </Loaded>
  );
}
