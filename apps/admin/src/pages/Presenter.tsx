import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { useCtx } from '@/components/Layout';
import {
  Button,
  ErrorText,
  Input,
  Loaded,
  Panel,
  Saved,
  Select,
  Textarea,
  Title,
} from '@/components/ui';
import { api } from '@/lib/api';
import { isManager, LANGUAGES, type Presenter } from '@/lib/types';

function Form({
  initial,
  productId,
  edit,
}: {
  initial: Presenter;
  productId: string;
  edit: boolean;
}) {
  const [form, setForm] = useState(initial);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () => api<Presenter>(`/products/${productId}/presenter`, 'PUT', form),
    onSuccess: (data) => client.setQueryData(['presenter', productId], data),
  });
  const set = <K extends keyof Presenter>(key: K, value: Presenter[K]) => {
    save.reset();
    setForm((f) => ({ ...f, [key]: value }));
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate();
  };
  return (
    <Panel>
      <form onSubmit={submit}>
        <fieldset disabled={!edit} className="flex flex-col gap-3">
          <Input
            label="Presenter name"
            required
            value={form.name}
            onChange={(e) => set('name', e.target.value)}
          />
          <Select
            label="Avatar"
            hint="If the face fails, the meeting continues with voice only."
            value={form.avatar}
            onChange={(e) => set('avatar', e.target.value as Presenter['avatar'])}
          >
            <option value="none">Voice only</option>
            <option value="simli">Simli</option>
            <option value="anam">Anam</option>
          </Select>
          {form.avatar !== 'none' && (
            <Input
              label="Avatar id"
              hint="The face id from your Simli or Anam account."
              required
              value={form.avatar_id}
              onChange={(e) => set('avatar_id', e.target.value)}
            />
          )}
          <Input
            label="Voice id"
            hint="From your voice provider. Empty = default voice."
            value={form.voice}
            onChange={(e) => set('voice', e.target.value)}
          />
          <fieldset className="flex flex-wrap gap-4">
            <legend className="text-sm font-medium">Languages</legend>
            {(Object.keys(LANGUAGES) as (keyof typeof LANGUAGES)[]).map((code) => (
              <label key={code} className="flex min-h-11 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={form.languages.includes(code)}
                  onChange={(e) =>
                    set(
                      'languages',
                      e.target.checked
                        ? [...form.languages, code]
                        : form.languages.filter((l) => l !== code),
                    )
                  }
                />
                {LANGUAGES[code]}
              </label>
            ))}
          </fieldset>
          <Textarea
            label="Greeting"
            hint="Empty = a short standard greeting."
            value={form.greeting}
            onChange={(e) => set('greeting', e.target.value)}
          />
          <Select
            label="Tone"
            value={form.tone}
            onChange={(e) => set('tone', e.target.value as Presenter['tone'])}
          >
            <option value="friendly">Friendly</option>
            <option value="formal">Formal</option>
          </Select>
          <Input
            label="Arrow colour"
            type="color"
            value={form.arrow_color}
            onChange={(e) => set('arrow_color', e.target.value)}
          />
          <ErrorText error={save.error} />
          {edit && (
            <Button type="submit" disabled={save.isPending}>
              Save settings
            </Button>
          )}
          <Saved show={save.isSuccess} />
        </fieldset>
      </form>
    </Panel>
  );
}

export function PresenterPage() {
  const { me, productId } = useCtx();
  const query = useQuery({
    queryKey: ['presenter', productId],
    queryFn: () => api<Presenter>(`/products/${productId}/presenter`),
  });
  return (
    <>
      <Title
        text="Presenter settings"
        description="How Maya looks, sounds and greets your customers."
      />
      <Loaded query={query}>
        {(data) => <Form initial={data} productId={productId} edit={isManager(me.role)} />}
      </Loaded>
    </>
  );
}
