/** Learning plans: one checklist of tasks per type of customer (role). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { useCtx } from '@/components/Layout';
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
  Title,
} from '@/components/ui';
import { api } from '@/lib/api';
import { canEditKnowledge, type CustomerRole, type PlanItem } from '@/lib/types';

interface Task {
  id: string;
  name: string;
  key: string;
}
interface Row {
  uid: string; // the task id (a task is in a plan at most once)
  title: string;
  why?: string; // from the AI draft
}

/** "Front desk" -> "front_desk": the role key the API wants. */
export function roleKey(name: string): string {
  return name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^[^a-z]+|_+$/g, '')
    .slice(0, 31);
}

export function Plans() {
  const { me, productId } = useCtx();
  const base = `/products/${productId}`;
  const client = useQueryClient();
  const edit = canEditKnowledge(me.role);

  const roles = useQuery({
    queryKey: ['roles', productId],
    queryFn: () => api<CustomerRole[]>(`${base}/roles`),
  });
  const tasks = useQuery({
    queryKey: ['workflows', productId],
    queryFn: () => api<Task[]>(`${base}/workflows`),
  });
  const [chosen, setChosen] = useState('');
  const roleId = chosen || roles.data?.[0]?.id || '';
  const plan = useQuery({
    queryKey: ['plan', productId, roleId],
    queryFn: () => api<PlanItem[]>(`${base}/roles/${roleId}/plan`),
    enabled: !!roleId,
  });

  // The list being edited. null = not touched yet: show what is saved.
  const [rows, setRows] = useState<Row[] | null>(null);
  const [rowsFor, setRowsFor] = useState(roleId);
  if (rowsFor !== roleId) {
    setRowsFor(roleId);
    setRows(null);
  }
  const shown: Row[] =
    rows ?? (plan.data ?? []).map((i) => ({ uid: i.workflow_id, title: i.title }));
  const [adding, setAdding] = useState('');
  const [newRole, setNewRole] = useState('');
  const [saved, setSaved] = useState(false);

  const titleOf = (id: string) => tasks.data?.find((t) => t.id === id)?.name ?? 'Task';
  const change = (next: Row[]) => {
    setRows(next);
    setSaved(false);
  };

  const addRole = useMutation({
    mutationFn: () =>
      api<CustomerRole>(`${base}/roles`, 'POST', { key: roleKey(newRole), name: newRole }),
    onSuccess: (role) => {
      setNewRole('');
      setChosen(role.id);
      return client.invalidateQueries({ queryKey: ['roles', productId] });
    },
  });
  const removeRole = useMutation({
    mutationFn: () => api(`${base}/roles/${roleId}`, 'DELETE'),
    onSuccess: () => {
      setChosen('');
      return client.invalidateQueries({ queryKey: ['roles', productId] });
    },
  });
  const save = useMutation({
    mutationFn: () =>
      api<PlanItem[]>(`${base}/roles/${roleId}/plan`, 'PUT', {
        workflow_ids: shown.map((r) => r.uid),
      }),
    onSuccess: () => {
      setRows(null);
      setSaved(true);
      void client.invalidateQueries({ queryKey: ['roles', productId] });
      return client.invalidateQueries({ queryKey: ['plan', productId, roleId] });
    },
  });
  const draft = useMutation({
    mutationFn: () =>
      api<{ workflow_ids: string[]; reasons: string[] }>(
        `${base}/roles/${roleId}/plan/draft`,
        'POST',
      ),
    onSuccess: (d) =>
      change(d.workflow_ids.map((id, n) => ({ uid: id, title: titleOf(id), why: d.reasons[n] }))),
  });

  const submitRole = (e: FormEvent) => {
    e.preventDefault();
    addRole.mutate();
  };
  const role = roles.data?.find((r) => r.id === roleId);
  const free = tasks.data?.filter((t) => !shown.some((r) => r.uid === t.id)) ?? [];

  return (
    <>
      <Title text="Learning plans" description="What each role learns, in order." />
      <p className="mb-4 max-w-2xl text-sm text-ink/80">
        Each type of customer gets a checklist of tasks. The AI teaches one task, then the customer
        tries it alone. Progress is saved, so the next meeting continues where they stopped.
      </p>

      <Loaded query={roles}>
        {(list) => (
          <Panel>
            <div className="flex flex-wrap items-end gap-3">
              {list.length > 0 && (
                <Select
                  label="Customer role"
                  value={roleId}
                  onChange={(e) => setChosen(e.target.value)}
                >
                  {list.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} ({r.items} tasks)
                    </option>
                  ))}
                </Select>
              )}
              {edit && (
                <form onSubmit={submitRole} className="flex items-end gap-2">
                  <Input
                    label="New role"
                    placeholder="Front desk"
                    required
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value)}
                  />
                  <Button type="submit" variant="plain" disabled={addRole.isPending}>
                    Add role
                  </Button>
                </form>
              )}
            </div>
            <ErrorText error={addRole.error ?? removeRole.error} />
          </Panel>
        )}
      </Loaded>

      {role && (
        <>
          <Title text={`Plan for ${role.name}`}>
            {edit && (
              <div className="flex flex-wrap gap-2">
                <Button variant="plain" onClick={() => draft.mutate()} disabled={draft.isPending}>
                  {draft.isPending ? 'Drafting…' : 'AI draft from knowledge'}
                </Button>
                <Button onClick={() => save.mutate()} disabled={save.isPending || rows === null}>
                  Save plan
                </Button>
              </div>
            )}
          </Title>
          <ErrorText error={draft.error ?? save.error} />
          <Saved show={saved} />
          {draft.isSuccess && rows !== null && (
            <p role="status" className="mb-3 text-sm">
              The AI suggested {rows.length} tasks. Check them, then press Save plan.
            </p>
          )}

          <Loaded query={plan}>
            {() =>
              shown.length === 0 ? (
                <Empty
                  title="No tasks yet"
                  hint="Add tasks below, or press 'AI draft from knowledge'."
                />
              ) : (
                <StepList
                  noun="Task"
                  steps={shown}
                  onChange={change}
                  render={(row) => (
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-medium">{row.title}</p>
                        {row.why && <p className="text-sm text-ink/70">{row.why}</p>}
                      </div>
                      {edit && (
                        <Button
                          variant="danger"
                          onClick={() => change(shown.filter((r) => r.uid !== row.uid))}
                        >
                          Remove
                        </Button>
                      )}
                    </div>
                  )}
                />
              )
            }
          </Loaded>

          {edit && (
            <Panel>
              <div className="flex flex-wrap items-end gap-2">
                <Select
                  label="Add a task"
                  value={adding}
                  onChange={(e) => setAdding(e.target.value)}
                >
                  <option value="">Choose a task</option>
                  {free.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
                <Button
                  variant="plain"
                  disabled={!adding}
                  onClick={() => {
                    change([...shown, { uid: adding, title: titleOf(adding) }]);
                    setAdding('');
                  }}
                >
                  Add
                </Button>
                <ConfirmButton
                  label="Delete role"
                  className="ml-auto"
                  disabled={removeRole.isPending}
                  title={`Delete the role ${role.name} and its plan?`}
                  description="Customers with this role no longer get a plan. This cannot be undone."
                  onConfirm={() => removeRole.mutate()}
                />
              </div>
            </Panel>
          )}
        </>
      )}
    </>
  );
}
