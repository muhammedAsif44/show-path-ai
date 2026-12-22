import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { useCtx } from '@/components/Layout';
import { Button, Empty, ErrorText, Input, Loaded, Panel, Select, Title } from '@/components/ui';
import { api } from '@/lib/api';
import { lines } from '@/lib/forms';
import {
  canEditKnowledge,
  isManager,
  type Product,
  type Question,
  type TestRun,
} from '@/lib/types';

type Kind = 'facts' | 'workflow' | 'not_sure';
interface Task {
  id: string;
  name: string;
  key: string;
}

const LABELS: Record<string, string> = {
  workflow_chosen: 'Opens the right task',
  key_facts: 'Answer has the expected words',
  groundedness: 'Answer uses only your knowledge',
  not_sure_correct: 'Says "not sure" at the right time',
};

export function TestPage() {
  const { me, productId } = useCtx();
  const base = `/products/${productId}`;
  const client = useQueryClient();
  const edit = canEditKnowledge(me.role);

  const questions = useQuery({
    queryKey: ['questions', productId],
    queryFn: () => api<Question[]>(`${base}/questions`),
  });
  const runs = useQuery({
    queryKey: ['runs', productId],
    queryFn: () => api<TestRun[]>(`${base}/evals`),
    refetchInterval: (q) =>
      ['queued', 'running'].includes(q.state.data?.[0]?.status ?? '') ? 3000 : false,
  });
  const tasks = useQuery({
    queryKey: ['workflows', productId],
    queryFn: () => api<Task[]>(`${base}/workflows`),
  });
  const products = useQuery({ queryKey: ['products'], queryFn: () => api<Product[]>('/products') });
  const live = products.data?.find((p) => p.id === productId)?.is_live ?? false;

  const [text, setText] = useState('');
  const [kind, setKind] = useState<Kind>('facts');
  const [words, setWords] = useState('');
  const [task, setTask] = useState('');

  const add = useMutation({
    mutationFn: () =>
      api(`${base}/questions`, 'POST', {
        question: text,
        facts: kind === 'facts' ? lines(words) : [],
        workflow: kind === 'workflow' ? task : null,
        not_sure: kind === 'not_sure',
      }),
    onSuccess: () => {
      setText('');
      setWords('');
      return client.invalidateQueries({ queryKey: ['questions', productId] });
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`${base}/questions/${id}`, 'DELETE'),
    onSettled: () => client.invalidateQueries({ queryKey: ['questions', productId] }),
  });
  const run = useMutation({
    mutationFn: () => api(`${base}/evals`, 'POST'),
    onSettled: () => client.invalidateQueries({ queryKey: ['runs', productId] }),
  });
  const goLive = useMutation({
    mutationFn: (value: boolean) => api(`${base}/live`, 'PUT', { live: value }),
    onSettled: () => client.invalidateQueries({ queryKey: ['products'] }),
  });

  const latest = runs.data?.[0];
  const busy = latest?.status === 'queued' || latest?.status === 'running';
  const passed = latest?.status === 'done' && latest.passed;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate();
  };

  return (
    <>
      <Title
        text="Test the AI"
        description="An exam with your questions. Pass it before going live."
      >
        {edit && (
          <Button onClick={() => run.mutate()} disabled={busy || run.isPending}>
            {busy ? 'Testing…' : 'Run test'}
          </Button>
        )}
      </Title>
      <ErrorText error={run.error} />

      <Panel>
        <div className="flex flex-wrap items-center gap-3">
          <p className="mr-auto text-sm">
            <strong>{live ? 'Live' : 'Not live'}</strong>.{' '}
            {live
              ? 'You can create customer links.'
              : 'Customer links are blocked until a test passes and you go live.'}
          </p>
          {isManager(me.role) && (
            <Button
              variant={live ? 'danger' : 'primary'}
              disabled={goLive.isPending || (!live && !passed)}
              onClick={() => goLive.mutate(!live)}
            >
              {live ? 'Take offline' : 'Go live'}
            </Button>
          )}
        </div>
        <ErrorText error={goLive.error} />
      </Panel>

      <h2 className="mb-2 font-semibold">Latest result</h2>
      <Loaded query={runs}>
        {() =>
          !latest ? (
            <Empty title="Not tested yet" hint="Add at least 5 questions, then press Run test." />
          ) : (
            <Panel>
              <p className="text-sm font-semibold" role="status">
                {busy
                  ? 'Waiting for the test to finish. This takes a few minutes.'
                  : passed
                    ? 'Passed'
                    : 'Not passed'}
              </p>
              <ErrorText error={latest.error} />
              <ul className="mt-2 text-sm">
                {latest.scores.map((s) => (
                  <li key={s.name}>
                    {s.ok ? '✓' : '✗'} {LABELS[s.name] ?? s.name}: {s.passed} of {s.total} (needs{' '}
                    {Math.round(s.minimum * 100)}%)
                  </li>
                ))}
              </ul>
              {latest.failures.length > 0 && (
                <>
                  <p className="mt-3 text-sm font-semibold">What went wrong</p>
                  <ul className="list-disc pl-5 text-sm">
                    {latest.failures.map((f) => (
                      <li key={f}>{f}</li>
                    ))}
                  </ul>
                </>
              )}
            </Panel>
          )
        }
      </Loaded>

      <h2 className="mb-2 mt-6 font-semibold">Test questions</h2>
      {edit && (
        <Panel>
          <form onSubmit={submit} className="flex flex-col gap-3">
            <Input
              label="Question a customer may ask"
              required
              minLength={3}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <Select
              label="A good answer"
              value={kind}
              onChange={(e) => setKind(e.target.value as Kind)}
            >
              <option value="facts">Contains these words</option>
              <option value="workflow">Opens this task</option>
              <option value="not_sure">Says it is not sure</option>
            </Select>
            {kind === 'facts' && (
              <Input
                label="Word that must be in the answer"
                required
                value={words}
                onChange={(e) => setWords(e.target.value)}
              />
            )}
            {kind === 'workflow' && (
              <Select label="Task" required value={task} onChange={(e) => setTask(e.target.value)}>
                <option value="">Choose a task</option>
                {tasks.data?.map((t) => (
                  <option key={t.id} value={t.key}>
                    {t.name}
                  </option>
                ))}
              </Select>
            )}
            <ErrorText error={add.error} />
            <Button type="submit" disabled={add.isPending}>
              Add question
            </Button>
          </form>
        </Panel>
      )}
      <ErrorText error={remove.error} />
      <Loaded query={questions}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty title="No questions yet" hint="Write what real customers ask." />
          ) : (
            rows.map((q) => (
              <Panel key={q.id}>
                <div className="flex flex-wrap items-center gap-3">
                  <div className="mr-auto">
                    <p className="font-medium">{q.question}</p>
                    <p className="text-sm text-ink/70">
                      {q.workflow
                        ? `opens task ${q.workflow}`
                        : q.not_sure
                          ? 'says not sure'
                          : `contains: ${q.facts.join(', ')}`}
                    </p>
                  </div>
                  {edit && (
                    <Button
                      variant="danger"
                      aria-label={`Delete question ${q.question}`}
                      onClick={() => remove.mutate(q.id)}
                    >
                      Delete
                    </Button>
                  )}
                </div>
              </Panel>
            ))
          )
        }
      </Loaded>
    </>
  );
}
