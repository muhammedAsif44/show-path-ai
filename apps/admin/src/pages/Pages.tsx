import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { useCtx } from '@/components/Layout';
import { ShotPreview } from '@/components/ShotPreview';
import {
  Button,
  ConfirmButton,
  Empty,
  ErrorText,
  Input,
  Loaded,
  Panel,
  Saved,
  Textarea,
  Title,
} from '@/components/ui';
import { api, API_URL, fileForm } from '@/lib/api';
import { lines, pageForm, problem } from '@/lib/forms';
import { canEditKnowledge, type PageBody, type PageCard, type PageElement } from '@/lib/types';

const BLANK: PageBody = {
  title: '',
  url_pattern: '',
  headings: [],
  description: '',
  menu_path: [],
  elements: [],
};

const bodyOf = (p: PageCard): PageBody => ({
  title: p.title,
  url_pattern: p.url_pattern,
  headings: p.headings,
  description: p.description,
  menu_path: p.menu_path,
  elements: p.elements,
});

function Editor({ page, onClose }: { page: PageCard | null; onClose: () => void }) {
  const { me, productId } = useCtx();
  const base = `/products/${productId}/pages`;
  const edit = canEditKnowledge(me.role);
  const [saved, setSaved] = useState(page);
  const [form, setForm] = useState<PageBody>(page ? bodyOf(page) : BLANK);
  const [headings, setHeadings] = useState(form.headings.join('\n'));
  const [menu, setMenu] = useState((form.menu_path ?? []).join('\n'));
  const [drawing, setDrawing] = useState<number | null>(null);
  const [shot, setShot] = useState(0); // changes the image address after a new upload
  const [invalid, setInvalid] = useState<string | null>(null);
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ['pages', productId] });

  const save = useMutation({
    mutationFn: (body: PageBody) =>
      saved ? api<PageCard>(`${base}/${saved.id}`, 'PUT', body) : api<PageCard>(base, 'POST', body),
    onSuccess: (data) => {
      setSaved(data);
      return refresh();
    },
  });
  const upload = useMutation({
    mutationFn: (file: File) =>
      api<PageCard>(`${base}/${saved!.id}/screenshot`, 'PUT', fileForm(file)),
    onSuccess: (data) => {
      setSaved(data);
      setShot((n) => n + 1);
      return refresh();
    },
  });
  const set = (changes: Partial<PageBody>) => {
    save.reset();
    setForm((f) => ({ ...f, ...changes }));
  };
  const setElement = (i: number, changes: Partial<PageElement>) =>
    set({ elements: form.elements.map((e, n) => (n === i ? { ...e, ...changes } : e)) });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = { ...form, headings: lines(headings), menu_path: lines(menu) };
    const bad = problem(pageForm, body);
    setInvalid(bad);
    if (!bad) save.mutate(body);
  };

  return (
    <Panel>
      <form onSubmit={submit} noValidate>
        <fieldset disabled={!edit} className="flex flex-col gap-3">
          <Input
            label="Page title"
            value={form.title}
            onChange={(e) => set({ title: e.target.value })}
          />
          <Input
            label="URL pattern"
            hint="For example /bookings or /bookings/:id"
            value={form.url_pattern}
            onChange={(e) => set({ url_pattern: e.target.value })}
          />
          <Textarea
            label="Headings"
            hint="One per line"
            value={headings}
            onChange={(e) => setHeadings(e.target.value)}
          />
          <Textarea
            label="Menu path to this page"
            hint="One menu name per line, in click order. For example: Front desk, then New booking."
            value={menu}
            onChange={(e) => setMenu(e.target.value)}
          />
          <Textarea
            label="Description"
            value={form.description}
            onChange={(e) => set({ description: e.target.value })}
          />

          {saved ? (
            <Input
              label="Screenshot"
              hint="PNG or JPEG. Do not include real customer data."
              type="file"
              accept="image/png,image/jpeg"
              onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])}
            />
          ) : (
            <p className="text-sm text-ink/70">Save the page first, then add a screenshot.</p>
          )}
          <ErrorText error={upload.error} />
          {saved?.has_screenshot && (
            <>
              <p className="text-sm" aria-live="polite">
                {drawing === null
                  ? 'Press "Mark on screenshot" next to a button, then drag a box over it.'
                  : `Drag a box over "${form.elements[drawing]?.name}".`}
              </p>
              <ShotPreview
                src={`${API_URL}${base}/${saved.id}/screenshot?v=${shot}`}
                box={drawing === null ? null : form.elements[drawing]?.box}
                label={drawing === null ? undefined : form.elements[drawing]?.name}
                onDraw={
                  drawing === null || !edit ? undefined : (box) => setElement(drawing, { box })
                }
              />
            </>
          )}

          <h2 className="font-semibold">Buttons and what each does</h2>
          {form.elements.map((el, i) => (
            <div key={i} className="grid gap-2 rounded-lg border border-ink/10 p-3 sm:grid-cols-2">
              <Input
                label="Button name"
                value={el.name}
                onChange={(e) => setElement(i, { name: e.target.value })}
              />
              <Input
                label="Type"
                hint="button, link, field, menu…"
                value={el.role}
                onChange={(e) => setElement(i, { role: e.target.value })}
              />
              <div className="sm:col-span-2">
                <Input
                  label="What it does"
                  value={el.purpose}
                  onChange={(e) => setElement(i, { purpose: e.target.value })}
                />
              </div>
              <div className="flex flex-wrap gap-2 sm:col-span-2">
                {saved?.has_screenshot && (
                  <Button
                    variant="plain"
                    aria-pressed={drawing === i}
                    onClick={() => setDrawing(drawing === i ? null : i)}
                  >
                    {el.box ? 'Marked: change' : 'Mark on screenshot'}
                  </Button>
                )}
                <Button
                  variant="danger"
                  onClick={() => {
                    setDrawing(null);
                    set({ elements: form.elements.filter((_, n) => n !== i) });
                  }}
                >
                  Remove button
                </Button>
              </div>
            </div>
          ))}
          <Button
            variant="plain"
            onClick={() =>
              set({ elements: [...form.elements, { name: '', role: 'button', purpose: '' }] })
            }
          >
            Add button
          </Button>

          <ErrorText error={invalid ?? save.error} />
          <Saved show={save.isSuccess} />
          {edit && (
            <Button type="submit" disabled={save.isPending}>
              Save page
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

export function Pages() {
  const { me, productId } = useCtx();
  const base = `/products/${productId}/pages`;
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['pages', productId], queryFn: () => api<PageCard[]>(base) });
  const [open, setOpen] = useState<PageCard | 'new' | null>(null);
  const remove = useMutation({
    mutationFn: (id: string) => api(`${base}/${id}`, 'DELETE'),
    onSettled: () => client.invalidateQueries({ queryKey: ['pages', productId] }),
  });
  const edit = canEditKnowledge(me.role);
  return (
    <>
      <Title text="Pages" description="Each screen of your product and what its buttons do.">
        {edit && <Button onClick={() => setOpen('new')}>New page</Button>}
      </Title>
      {open && (
        <Editor
          key={open === 'new' ? 'new' : open.id}
          page={open === 'new' ? null : open}
          onClose={() => setOpen(null)}
        />
      )}
      <ErrorText error={remove.error} />
      <Loaded query={query}>
        {(pages) =>
          pages.length === 0 ? (
            <Empty title="No pages yet" hint="Add your first screen so the AI can recognise it." />
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2">
              {pages.map((p) => (
                <li
                  key={p.id}
                  className="flex flex-col gap-2 rounded-xl border border-ink/10 bg-white p-4"
                >
                  <p className="font-semibold">{p.title}</p>
                  <p className="text-sm text-ink/70">
                    {p.url_pattern} · {p.elements.length} buttons
                    {p.has_screenshot ? ' · screenshot' : ''}
                  </p>
                  <div className="flex gap-2">
                    <Button
                      variant="plain"
                      aria-label={`Open ${p.title}`}
                      onClick={() => setOpen(p)}
                    >
                      {edit ? 'Edit' : 'View'}
                    </Button>
                    {edit && (
                      <ConfirmButton
                        label="Delete"
                        ariaLabel={`Delete ${p.title}`}
                        title={`Delete page "${p.title}"?`}
                        description="Steps that use it are removed from tasks. This cannot be undone."
                        onConfirm={() => remove.mutate(p.id)}
                      />
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </>
  );
}
