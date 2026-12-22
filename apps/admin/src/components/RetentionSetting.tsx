import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { api } from '@/lib/api';
import { Button, ErrorText, Input, Loaded, Panel, Saved } from './ui';

interface CompanySettings {
  transcript_retention_days: number;
  human_onboarding_hours: number;
}

function Form({ saved }: { saved: CompanySettings }) {
  const client = useQueryClient();
  const [days, setDays] = useState(String(saved.transcript_retention_days));
  const [hours, setHours] = useState(String(saved.human_onboarding_hours));
  const save = useMutation({
    mutationFn: () =>
      api<CompanySettings>('/company/settings', 'PUT', {
        transcript_retention_days: Number(days),
        human_onboarding_hours: Number(hours),
      }),
    onSuccess: (data) => client.setQueryData(['company-settings'], data),
  });
  const daysOk = /^\d{1,4}$/.test(days) && Number(days) <= 3650;
  const hoursOk = /^\d{1,4}(\.\d)?$/.test(hours) && Number(hours) <= 1000;
  const valid = daysOk && hoursOk;
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) save.mutate();
      }}
    >
      <div className="w-56">
        <Input
          label="Keep meeting transcripts (days)"
          hint="0 = do not save transcripts. Older ones are deleted every hour."
          inputMode="numeric"
          value={days}
          aria-invalid={!valid}
          onChange={(e) => {
            save.reset();
            setDays(e.target.value.trim());
          }}
        />
      </div>
      <div className="w-56">
        <Input
          label="Hours a human onboarding takes"
          hint="Insights uses it to estimate the hours the AI saved."
          inputMode="decimal"
          value={hours}
          aria-invalid={!hoursOk}
          onChange={(e) => {
            save.reset();
            setHours(e.target.value.trim());
          }}
        />
      </div>
      <Button type="submit" disabled={!valid || save.isPending}>
        Save
      </Button>
      <Saved show={save.isSuccess} />
      {!daysOk && (
        <p className="w-full text-sm text-[#b83a1c]">Days: enter a number from 0 to 3650.</p>
      )}
      {!hoursOk && (
        <p className="w-full text-sm text-[#b83a1c]">Hours: enter a number from 0 to 1000.</p>
      )}
      <ErrorText error={save.error} />
    </form>
  );
}

/** How long the company keeps the text of its meetings (managers only, on the Team page). */
export function RetentionSetting() {
  const query = useQuery({
    queryKey: ['company-settings'],
    queryFn: () => api<CompanySettings>('/company/settings'),
  });
  return (
    <Panel>
      <h2 className="mb-3 font-semibold">Company settings</h2>
      <Loaded query={query}>{(saved) => <Form saved={saved} />}</Loaded>
    </Panel>
  );
}
