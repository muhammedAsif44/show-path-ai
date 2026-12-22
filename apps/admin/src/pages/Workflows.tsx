import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useCtx } from '@/components/Layout';
import { ShotPreview } from '@/components/ShotPreview';
import { StepList } from '@/components/StepList';
import {
  Button,
  ConfirmButton,
  Empty,
  ErrorText,
  Input,
  Loaded,
  Panel,
  Saved,
  Select,
  Textarea,
  Title,
} from '@/components/ui';
import { api, API_URL } from '@/lib/api';
import { lines, problem, workflowForm } from '@/lib/forms';
import {
  canEditKnowledge,
  LANGUAGES,
  type PageCard,
  type Presenter,
  type Step,
  type WorkflowBody,
} from '@/lib/types';

interface Summary {
  id: string;
  name: string;
  description: string;
}
type Draft = Step & { uid: string };

const newStep = (): Draft => ({
  uid: crypto.randomUUID(),
  page_id: '',
  target: { text: '', role: '' },
  narration: { en: '', ml: '', hi: '' },
  optional: false,
});

function StepFields({
  step,
  pages,
  color,
  onChange,
}: {
  step: Draft;
  pages: PageCard[];
  color: string;
  onChange: (s: Draft) => void;
}) {
  const { productId } = useCtx();
  const page = pages.find((p) => p.id === step.page_id);
  const element = page?.elements.find((e) => e.name === step.target.text);
  // A button from an older task may not be on the page card; keep it in the list.
  const names = page?.elements.map((e) => e.name) ?? [];
  if (step.target.text && !names.includes(step.target.text)) names.push(step.target.text);
  const choose = (text: string) =>
    onChange({
      ...step,
      target: { text, role: page?.elements.find((x) => x.name === text)?.role ?? 'button' },
    });
  return (
    <div className="flex flex-col gap-3">
      <Select
        label="Page"
        value={step.page_id}
        onChange={(e) =>
          onChange({ ...step, page_id: e.target.value, target: { text: '', role: '' } })
        }
      >
        <option value="">Choose a page</option>
        {pages.map((p) => (
          <option key={p.id} value={p.id}>
            {p.title}
          </option>
        ))}
      </Select>
      <Select label="Button" value={step.target.text} onChange={(e) => choose(e.target.value)}>
        <option value="">Choose a button</option>
        {names.map((n) => (
          <option key={n}>{n}</option>
        ))}
      </Select>
      {(Object.keys(LANGUAGES) as (keyof typeof LANGUAGES)[]).map((code) => (
        <Textarea
          key={code}
          label={`What the AI says (${LANGUAGES[code]})`}
          value={step.narration[code] ?? ''}
          onChange={(e) =>
            onChange({ ...step, narration: { ...step.narration, [code]: e.target.value } })
          }
        />
      ))}
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={step.optional}
          onChange={(e) => onChange({ ...step, optional: e.target.checked })}
        />
        Optional step
      </label>
      {step.target.text &&
        (page?.has_screenshot && element?.box ? (
          <ShotPreview
            src={`${API_URL}/products/${productId}/pages/${page.id}/screenshot`}
            box={element.box}
            color={color}
          />
        ) : (
          <p className="text-sm text-ink/70">
            No preview: add a screenshot and mark this button on the Pages screen.
          </p>
        ))}
    </div>
  );
}

function Editor({
  id,
  initial,
  pages,
  onClose,
}: {
  id: string | null;
  initial: WorkflowBody;
  pages: PageCard[];
  onClose: () => void;
}) {
  const { me, productId } = useCtx();
  const base = `/products/${productId}/workflows`;
  const edit = canEditKnowledge(me.role);
  const [savedId, setSavedId] = useState(id);
  const [name, setName] = useState(initial.name);
  const [description, setDescription] = useState(initial.description);
  const [questions, setQuestions] = useState(initial.example_questions.join('\n'));
  const [steps, setSteps] = useState<Draft[]>(() =>
    initial.steps.length
      ? initial.steps.map((s) => ({ ...s, uid: crypto.randomUUID() }))
      : [newStep()],
  );
  const [invalid, setInvalid] = useState<string | null>(null);
  const client = useQueryClient();
  const presenter = useQuery({
    queryKey: ['presenter', productId],
    queryFn: () => api<Presenter>(`/products/${productId}/presenter`),
  });
  const save = useMutation({
    mutationFn: (body: WorkflowBody) =>
      savedId
        ? api<{ id: string }>(`${base}/${savedId}`, 'PUT', body)
        : api<{ id: string }>(base, 'POST', body),
    onSuccess: (data) => {
      setSavedId(data.id);
      return client.invalidateQueries({ queryKey: ['workflows', productId] });
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body: WorkflowBody = {
      name,
      description,
      example_questions: lines(questions),
      steps: steps.map((s) => ({
        page_id: s.page_id,
        target: s.target,
        narration: s.narration,
        optional: s.optional,
      })),
    };
    const bad = problem(workflowForm, body);
    setInvalid(bad);
    if (!bad) save.mutate(body);
  };
  const change = (next: Draft[]) => {
    save.reset();
    setSteps(next);
  };
  return (
    <Panel>
      <form onSubmit={submit} noValidate>
        <fieldset disabled={!edit} className="flex flex-col gap-3">
          <Input label="Task name" value={name} onChange={(e) => setName(e.target.value)} />
          <Textarea
            label="Description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <Textarea
            label="Questions customers ask"
            hint="One per line"
            value={questions}
            onChange={(e) => setQuestions(e.target.value)}
          />
          <StepList
            steps={steps}
            onChange={change}
            render={(step, i) => (
              <>
                <StepFields
                  step={step}
                  pages={pages}
                  color={presenter.data?.arrow_color ?? '#FF6B4A'}
                  onChange={(s) => change(steps.map((old, n) => (n === i ? s : old)))}
                />
                <Button
                  variant="danger"
                  className="mt-2"
                  onClick={() => change(steps.filter((_, n) => n !== i))}
                >
                  Remove step
                </Button>
              </>
            )}
          />
          <Button variant="plain" onClick={() => change([...steps, newStep()])}>
            Add step
          </Button>
          <ErrorText error={invalid ?? save.error} />
          <Saved show={save.isSuccess} />
          {edit && (
            <Button type="submit" disabled={save.isPending}>
              Save task
            </Button>
          )}
        </fieldset>
        <Button variant="plain" className="mt-2" onClick={onClose}>
          Close
        </Button>
      </form>
    </Panel>
  );
}

function Open({ id, pages, onClose }: { id: string; pages: PageCard[]; onClose: () => void }) {
  const { productId } = useCtx();
  const query = useQuery({
    queryKey: ['workflow', id],
    queryFn: () => api<WorkflowBody>(`/products/${productId}/workflows/${id}`),
    staleTime: Infinity,
    gcTime: 0, // read again the next time it is opened
  });
  return (
    <Loaded query={query}>
      {(flow) => <Editor id={id} initial={flow} pages={pages} onClose={onClose} />}
    </Loaded>
  );
}

export function Workflows() {
  const { me, productId } = useCtx();
  const base = `/products/${productId}/workflows`;
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ['workflows', productId],
    queryFn: () => api<Summary[]>(base),
  });
  const pages = useQuery({
    queryKey: ['pages', productId],
    queryFn: () => api<PageCard[]>(`/products/${productId}/pages`),
  });
  // A link from Insights (Outdated steps) opens the workflow straight away: ?workflow=<id>
  const [params] = useSearchParams();
  const [open, setOpen] = useState<string | null>(params.get('workflow'));
  const remove = useMutation({
    mutationFn: (id: string) => api(`${base}/${id}`, 'DELETE'),
    onSettled: () => client.invalidateQueries({ queryKey: ['workflows', productId] }),
  });
  const edit = canEditKnowledge(me.role);
  const close = () => setOpen(null);
  return (
    <>
      <Title
        text="Workflows"
        description="Step-by-step tasks Maya guides customers through with arrows."
      >
        {edit && <Button onClick={() => setOpen('new')}>New task</Button>}
      </Title>
      {open && (
        <Loaded query={pages}>
          {(all) =>
            open === 'new' ? (
              <Editor
                id={null}
                initial={{ name: '', description: '', example_questions: [], steps: [] }}
                pages={all}
                onClose={close}
              />
            ) : (
              <Open key={open} id={open} pages={all} onClose={close} />
            )
          }
        </Loaded>
      )}
      <ErrorText error={remove.error} />
      <Loaded query={list}>
        {(flows) =>
          flows.length === 0 ? (
            <Empty title="No tasks yet" hint="Add pages first, then write the steps of a task." />
          ) : (
            flows.map((f) => (
              <Panel key={f.id}>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="mr-auto">
                    <p className="font-semibold">{f.name}</p>
                    <p className="text-sm text-ink/70">{f.description}</p>
                  </div>
                  <Button
                    variant="plain"
                    aria-label={`Open ${f.name}`}
                    onClick={() => setOpen(f.id)}
                  >
                    {edit ? 'Edit' : 'View'}
                  </Button>
                  {edit && (
                    <ConfirmButton
                      label="Delete"
                      ariaLabel={`Delete ${f.name}`}
                      title={`Delete task "${f.name}"?`}
                      description="Maya can no longer guide customers through it. This cannot be undone."
                      onConfirm={() => remove.mutate(f.id)}
                    />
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
