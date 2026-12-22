/** Booking: weekly hours for the public booking page, and the list of upcoming bookings. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useCtx } from '@/components/Layout';
import {
  Button,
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
import { DAYS, isManager, type Availability, type Booking as Row, type Day } from '@/lib/types';

const DAY_NAMES: Record<Day, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
};
const SLOT_LENGTHS = [15, 30, 45, 60, 90];

/** Every time zone the browser knows, with the chosen one first if it is unusual. */
function zones(current: string): string[] {
  const all = Intl.supportedValuesOf('timeZone');
  return all.includes(current) ? all : [current, ...all];
}

/** The first problem in the hours, or null when they are fine. The API checks again. */
export function hoursProblem(weekly: Availability['weekly']): string | null {
  for (const day of DAYS) {
    for (const [start, end] of weekly[day] ?? []) {
      if (!start || !end) return `${DAY_NAMES[day]}: fill in both times.`;
      if (start >= end) return `${DAY_NAMES[day]}: the start must be before the end.`;
    }
  }
  return null;
}

export function Booking() {
  const { productId } = useCtx();
  const availability = useQuery({
    queryKey: ['availability', productId],
    queryFn: () => api<Availability>(`/products/${productId}/availability`),
  });
  const bookings = useQuery({
    queryKey: ['bookings', productId],
    queryFn: () => api<Row[]>(`/products/${productId}/bookings`),
  });
  return (
    <>
      <Title text="Booking" description="When customers can book an onboarding meeting." />
      <Loaded query={availability}>
        {(data) => <Hours key={productId} productId={productId} saved={data} />}
      </Loaded>
      <Panel>
        <h2 className="mb-3 font-semibold">Upcoming bookings</h2>
        <Loaded query={bookings}>
          {(rows) => <Upcoming rows={rows} zone={availability.data?.timezone ?? 'Asia/Kolkata'} />}
        </Loaded>
      </Panel>
    </>
  );
}

function Hours({ productId, saved }: { productId: string; saved: Availability }) {
  const { me } = useCtx();
  const edit = isManager(me.role);
  const client = useQueryClient();
  const [timezone, setTimezone] = useState(saved.timezone);
  const [slot, setSlot] = useState(saved.slot_minutes);
  const [weekly, setWeekly] = useState(saved.weekly);
  const [problem, setProblem] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: (week: Availability['weekly']) =>
      api<Availability>(`/products/${productId}/availability`, 'PUT', {
        timezone,
        slot_minutes: slot,
        weekly: week,
      }),
    onSuccess: (data) => client.setQueryData(['availability', productId], data),
  });

  const open = DAYS.some((d) => (saved.weekly[d] ?? []).length > 0);
  const setDay = (day: Day, ranges: [string, string][]) => {
    save.reset();
    setWeekly((w) => ({ ...w, [day]: ranges }));
  };

  const submit = () => {
    const found = hoursProblem(weekly);
    setProblem(found);
    if (found) return;
    // Days with no hours are left out, so the saved data stays small.
    const kept: Availability['weekly'] = {};
    for (const day of DAYS) if (weekly[day]?.length) kept[day] = weekly[day];
    setWeekly(kept);
    save.mutate(kept);
  };

  return (
    <>
      <Panel>
        <h2 className="font-semibold">Your booking page</h2>
        <p className="mb-3 text-sm text-ink/70">
          {open
            ? 'Customers can pick a free time here. The product must be live.'
            : 'Closed. Add weekly hours below and save to open it.'}
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-64 flex-1">
            <Input
              label="Booking page address"
              readOnly
              value={saved.book_url}
              onFocus={(e) => e.target.select()}
            />
          </div>
          {open && (
            <a
              href={saved.book_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-11 items-center rounded-lg border border-ink/25 bg-white px-4 text-sm font-medium hover:bg-ink/5"
            >
              Open page
            </a>
          )}
        </div>
      </Panel>

      <Panel>
        <h2 className="font-semibold">Weekly hours</h2>
        <p className="mb-4 text-sm text-ink/70">
          Times when the AI guide can take a meeting. Customers see them in their own time zone.
        </p>
        <div className="mb-5 grid gap-3 sm:grid-cols-2">
          <Select
            label="Time zone"
            value={timezone}
            disabled={!edit}
            onChange={(e) => {
              save.reset();
              setTimezone(e.target.value);
            }}
          >
            {zones(timezone).map((z) => (
              <option key={z}>{z}</option>
            ))}
          </Select>
          <Select
            label="Meeting length"
            value={slot}
            disabled={!edit}
            onChange={(e) => {
              save.reset();
              setSlot(Number(e.target.value));
            }}
          >
            {SLOT_LENGTHS.map((m) => (
              <option key={m} value={m}>
                {m} minutes
              </option>
            ))}
          </Select>
        </div>

        <ul className="flex flex-col divide-y divide-ink/10">
          {DAYS.map((day) => (
            <DayRow
              key={day}
              day={day}
              ranges={weekly[day] ?? []}
              edit={edit}
              onChange={(r) => setDay(day, r)}
            />
          ))}
        </ul>

        {edit ? (
          <div className="mt-4 flex flex-col items-start gap-2">
            <ErrorText error={problem ?? save.error} />
            <Button onClick={submit} disabled={save.isPending}>
              Save hours
            </Button>
            <Saved show={save.isSuccess} />
          </div>
        ) : (
          <p className="mt-4 text-sm text-ink/70">Only owners and admins can change the hours.</p>
        )}
      </Panel>
    </>
  );
}

function DayRow({
  day,
  ranges,
  edit,
  onChange,
}: {
  day: Day;
  ranges: [string, string][];
  edit: boolean;
  onChange: (ranges: [string, string][]) => void;
}) {
  const name = DAY_NAMES[day];
  const change = (i: number, part: 0 | 1, value: string) =>
    onChange(ranges.map((r, j) => (j === i ? (part === 0 ? [value, r[1]] : [r[0], value]) : r)));
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-2 py-3">
      <span className="w-28 pt-2.5 text-sm font-medium">{name}</span>
      <div className="flex flex-1 flex-col gap-2">
        {ranges.length === 0 && <p className="pt-2.5 text-sm text-ink/60">Closed</p>}
        {ranges.map(([start, end], i) => (
          <div key={i} className="flex flex-wrap items-center gap-2">
            <input
              type="time"
              aria-label={`${name} from`}
              value={start}
              disabled={!edit}
              onChange={(e) => change(i, 0, e.target.value)}
              className="min-h-11 rounded-lg border border-ink/25 bg-white px-3 text-sm tabular-nums disabled:bg-ink/5"
            />
            <span className="text-sm text-ink/70">to</span>
            <input
              type="time"
              aria-label={`${name} to`}
              value={end}
              disabled={!edit}
              onChange={(e) => change(i, 1, e.target.value)}
              className="min-h-11 rounded-lg border border-ink/25 bg-white px-3 text-sm tabular-nums disabled:bg-ink/5"
            />
            {edit && (
              <Button
                variant="plain"
                aria-label={`Remove ${name} ${start} to ${end}`}
                onClick={() => onChange(ranges.filter((_, j) => j !== i))}
              >
                Remove
              </Button>
            )}
          </div>
        ))}
      </div>
      {edit && (
        <Button
          variant="plain"
          aria-label={`Add hours on ${name}`}
          onClick={() => onChange([...ranges, ['10:00', '17:00']])}
        >
          Add hours
        </Button>
      )}
    </li>
  );
}

function Upcoming({ rows, zone }: { rows: Row[]; zone: string }) {
  if (rows.length === 0)
    return <Empty title="No bookings yet" hint="Share the booking page with your customers." />;
  const when = new Intl.DateTimeFormat('en-GB', {
    timeZone: zone,
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Upcoming bookings, times in {zone}</caption>
        <thead className="text-ink/70">
          <tr>
            <th scope="col" className="py-2 pr-4 font-medium">
              When ({zone})
            </th>
            <th scope="col" className="py-2 pr-4 font-medium">
              Name
            </th>
            <th scope="col" className="py-2 font-medium">
              Email
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-ink/10">
          {rows.map((b) => (
            <tr key={b.id}>
              <td className="py-2 pr-4 tabular-nums">{when.format(new Date(b.starts_at))}</td>
              <td className="py-2 pr-4">{b.name}</td>
              <td className="py-2">{b.email}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
