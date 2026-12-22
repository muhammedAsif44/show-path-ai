import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { useCtx } from '@/components/Layout';
import { RetentionSetting } from '@/components/RetentionSetting';
import { Button, ErrorText, Input, Loaded, Panel, Select, Title } from '@/components/ui';
import { api } from '@/lib/api';
import type { Member, Role } from '@/lib/types';

export function Team() {
  const { me } = useCtx();
  const roles: Role[] =
    me.role === 'owner' ? ['owner', 'admin', 'editor', 'support'] : ['admin', 'editor', 'support'];
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Role>('editor');
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['team'], queryFn: () => api<Member[]>('/team') });
  const invite = useMutation({
    mutationFn: () => api<{ link: string }>('/team/invites', 'POST', { email, role }),
  });
  const change = useMutation({
    mutationFn: ([id, next]: [string, string]) => api(`/team/${id}`, 'PATCH', { role: next }),
    onSettled: () => client.invalidateQueries({ queryKey: ['team'] }),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    invite.mutate();
  };
  return (
    <>
      <Title
        text="Team"
        description="People who run Showpath, their roles, and company settings."
      />
      <RetentionSetting />
      <Panel>
        <form onSubmit={submit} className="flex flex-col gap-3">
          <Input
            label="Email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Select label="Role" value={role} onChange={(e) => setRole(e.target.value as Role)}>
            {roles.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </Select>
          <ErrorText error={invite.error} />
          <Button type="submit" disabled={invite.isPending}>
            Invite
          </Button>
          {invite.data && (
            <Input
              label="Send this link to them (works once, 7 days)"
              readOnly
              value={invite.data.link}
              onFocus={(e) => e.target.select()}
            />
          )}
        </form>
      </Panel>
      <ErrorText error={change.error} />
      <Loaded query={query}>
        {(members) =>
          members.map((m) => (
            <Panel key={m.user_id}>
              <Select
                label={`${m.name} (${m.email})`}
                value={m.role}
                disabled={m.role === 'owner' && me.role !== 'owner'}
                onChange={(e) => change.mutate([m.user_id, e.target.value])}
              >
                {(roles.includes(m.role) ? roles : [m.role]).map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </Select>
            </Panel>
          ))
        }
      </Loaded>
    </>
  );
}
