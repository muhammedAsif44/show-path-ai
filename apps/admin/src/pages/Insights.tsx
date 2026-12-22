import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link } from 'react-router-dom';

import { BarList, COLORS, Figure, LineChart, WeekBars } from '@/components/charts';
import { useCtx } from '@/components/Layout';
import { Button, Empty, ErrorText, Loaded, Panel, Title } from '@/components/ui';
import { API_URL, api } from '@/lib/api';
import {
  canEditKnowledge,
  isManager,
  type ConfusingPage,
  type KnowledgeGap,
  type OutdatedStep,
  type Overview,
  type RoleProgress,
  type TopQuestions,
} from '@/lib/types';

type Tab = 'overview' | 'questions' | 'pages' | 'gaps' | 'outdated';
const TABS: [Tab, string][] = [
  ['overview', 'Overview'],
  ['questions', 'Top questions'],
  ['pages', 'Confusing pages'],
  ['gaps', 'Knowledge gaps'],
  ['outdated', 'Outdated steps'],
];
const PRESETS = [7, 30, 90] as const;

const iso = (d: Date) => d.toISOString().slice(0, 10);
const daysAgo = (n: number) => iso(new Date(Date.now() - n * 86_400_000));

function Tile({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="rounded-xl border border-ink/10 bg-white p-4">
      <p className="text-sm text-ink/70">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      <p className="mt-1 text-xs text-ink/70">{hint}</p>
    </div>
  );
}

function PlanProgress({ productId }: { productId: string }) {
  const query = useQuery({
    queryKey: ['insights', productId, 'plans'],
    queryFn: () => api<RoleProgress[]>(`/products/${productId}/insights/plans`),
  });
  return (
    <Figure
      title="Learning plan progress by role"
      explain="How many plan tasks the customers of each role have finished. 100% means every customer of that role finished every task."
    >
      <Loaded query={query}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty
              title="No plans yet"
              hint="Make a learning plan for a role to see progress here."
            />
          ) : (
            <BarList
              unit="%"
              color={COLORS.violet}
              rows={rows.map((r) => ({
                label: r.role,
                value: r.percent_done,
                note: `${r.customers} customers, ${r.tasks} tasks, ${r.done} done`,
              }))}
            />
          )
        }
      </Loaded>
    </Figure>
  );
}

function OverviewTab({ productId, qs }: { productId: string; qs: string }) {
  const query = useQuery({
    queryKey: ['insights', productId, 'overview', qs],
    queryFn: () => api<Overview>(`/products/${productId}/insights/overview?${qs}`),
  });
  return (
    <Loaded query={query}>
      {(o) => (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Tile
              label="Meetings"
              value={String(o.meetings)}
              hint={`${o.finished_meetings} finished`}
            />
            <Tile
              label="Average length"
              value={o.avg_minutes === null ? '-' : `${o.avg_minutes} min`}
              hint="Of finished meetings"
            />
            <Tile
              label="Tasks finished"
              value={String(o.tasks_finished)}
              hint={`${o.practice_finished} practised alone`}
            />
            <Tile
              label="Rating"
              value={o.rating_avg === null ? '-' : `${o.rating_avg} / 5`}
              hint={`${o.rating_count} ratings`}
            />
            <Tile
              label="Human hours saved"
              value={String(o.hours_saved)}
              hint={`A human onboarding = ${o.human_hours_per_onboarding} h (change it on the Team page)`}
            />
            <Tile
              label="A person had to join"
              value={String(o.handoffs)}
              hint="Handoffs in this period"
            />
            <Tile
              label="Wrong clicks"
              value={String(o.wrong_clicks)}
              hint="Customers who clicked the wrong thing"
            />
            <Tile
              label="Cost per meeting"
              value={o.cost_per_meeting === null ? 'Not set' : `$${o.cost_per_meeting}`}
              hint={
                o.cost_total === null
                  ? 'Set the prices (SHOWPATH_API_COST_*) in services/api/.env'
                  : `$${o.cost_total} in total (estimate)`
              }
            />
          </div>
          <Figure
            title="Meetings and questions per day"
            explain="Violet: meetings started. Coral: questions customers asked. A day with many questions and few meetings means people are confused."
          >
            <LineChart
              label="Meetings and questions per day"
              labels={o.days.map((d) => d.day)}
              series={[
                { name: 'Meetings', color: COLORS.violet, values: o.days.map((d) => d.meetings) },
                { name: 'Questions', color: COLORS.coral, values: o.days.map((d) => d.questions) },
              ]}
            />
          </Figure>
          <PlanProgress productId={productId} />
        </>
      )}
    </Loaded>
  );
}

function QuestionsTab({ productId, qs }: { productId: string; qs: string }) {
  const { me } = useCtx();
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['insights', productId, 'questions', qs],
    queryFn: () => api<TopQuestions>(`/products/${productId}/insights/questions?${qs}`),
  });
  const refresh = useMutation({
    mutationFn: () => api(`/products/${productId}/insights/refresh`, 'POST'),
    onSuccess: () =>
      setTimeout(() => client.invalidateQueries({ queryKey: ['insights', productId] }), 8000),
  });
  return (
    <Loaded query={query}>
      {(data) => (
        <>
          <Panel>
            <p className="text-sm">
              Questions that mean the same thing are put in one group every night, and the AI gives
              each group a short name.{' '}
              {data.last_refresh
                ? `Last grouped: ${new Date(data.last_refresh).toLocaleString()}.`
                : 'Not grouped yet: it runs tonight, or press the button.'}
            </p>
            {isManager(me.role) && (
              <div className="mt-2 flex items-center gap-3">
                <Button
                  variant="plain"
                  onClick={() => refresh.mutate()}
                  disabled={refresh.isPending}
                >
                  Group questions now
                </Button>
                {refresh.isSuccess && (
                  <span role="status" className="text-sm text-[#0b6e55]">
                    Started. Reload in a minute.
                  </span>
                )}
                <ErrorText error={refresh.error} />
              </div>
            )}
          </Panel>
          {data.topics.length === 0 ? (
            <Empty
              title="No questions yet"
              hint="Run a few test meetings and ask questions. They appear here after the nightly grouping."
            />
          ) : (
            <Figure
              title="What customers ask most"
              explain="Each row is one topic. The bar is how many times it was asked. The small coral bars show how it changes week by week."
            >
              <ul className="flex flex-col gap-4">
                {data.topics.map((t) => (
                  <li key={t.id} className="flex flex-wrap items-center gap-4">
                    <div className="min-w-0 flex-1">
                      <p className="font-medium">
                        {t.name} <span className="tabular-nums text-ink/70">({t.count})</span>
                      </p>
                      <p className="text-sm text-ink/70">For example: "{t.example}"</p>
                      {t.unanswered > 0 && (
                        <p className="text-sm text-[#b83a1c]">
                          {t.unanswered} not answered by the AI
                        </p>
                      )}
                    </div>
                    <WeekBars weeks={t.weeks} label={`${t.name}: questions per week`} />
                  </li>
                ))}
              </ul>
            </Figure>
          )}
        </>
      )}
    </Loaded>
  );
}

function PagesTab({ productId, qs }: { productId: string; qs: string }) {
  const query = useQuery({
    queryKey: ['insights', productId, 'pages', qs],
    queryFn: () => api<ConfusingPage[]>(`/products/${productId}/insights/pages?${qs}`),
  });
  return (
    <Loaded query={query}>
      {(rows) =>
        rows.length === 0 ? (
          <Empty
            title="No confusing pages"
            hint="Nobody asked questions or clicked wrong in this period."
          />
        ) : (
          <Figure
            title="Where customers get lost"
            explain="Score = questions asked on the page + 2 for every wrong click + 1 for every hint. A high score means the page or its workflow needs a better explanation."
          >
            <BarList
              unit="points"
              color={COLORS.coral}
              rows={rows.map((r) => ({
                label: r.title,
                value: r.score,
                note: `${r.questions} questions, ${r.wrong_clicks} wrong clicks, ${r.hints} hints`,
              }))}
            />
            <p className="mt-3 text-sm">
              <Link className="underline" to={`/p/${productId}/pages`}>
                Open the Pages editor
              </Link>{' '}
              to improve a page card.
            </p>
          </Figure>
        )
      }
    </Loaded>
  );
}

function GapsTab({ productId, qs }: { productId: string; qs: string }) {
  const query = useQuery({
    queryKey: ['insights', productId, 'gaps', qs],
    queryFn: () => api<KnowledgeGap[]>(`/products/${productId}/insights/gaps?${qs}`),
  });
  return (
    <Loaded query={query}>
      {(rows) =>
        rows.length === 0 ? (
          <Empty title="No gaps" hint="The AI answered everything it was asked in this period." />
        ) : (
          <Figure
            title="Questions the AI could not answer"
            explain="The AI said it was not sure. Add a document, or answer them in a meeting transcript with Add to knowledge, and the AI will know next time."
          >
            <ul className="flex flex-col gap-3">
              {rows.map((g) => (
                <li key={g.id} className="rounded-lg bg-canvas p-3">
                  <p className="font-medium">
                    {g.name} <span className="tabular-nums text-ink/70">({g.count})</span>
                  </p>
                  <ul className="mt-1 list-disc pl-5 text-sm">
                    {g.examples.map((e) => (
                      <li key={e}>{e}</li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-sm">
              <Link className="underline" to={`/p/${productId}/documents`}>
                Add a document
              </Link>{' '}
              or{' '}
              <Link className="underline" to={`/p/${productId}/meetings`}>
                open meeting transcripts
              </Link>
              .
            </p>
          </Figure>
        )
      }
    </Loaded>
  );
}

function OutdatedTab({ productId }: { productId: string }) {
  const { me } = useCtx();
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['insights', productId, 'outdated'],
    queryFn: () => api<OutdatedStep[]>(`/products/${productId}/insights/outdated`),
  });
  const fixed = useMutation({
    mutationFn: (alertId: string) =>
      api(`/products/${productId}/insights/outdated/${alertId}/resolve`, 'POST'),
    onSuccess: () => client.invalidateQueries({ queryKey: ['insights', productId, 'outdated'] }),
  });
  return (
    <Loaded query={query}>
      {(rows) =>
        rows.length === 0 ? (
          <Empty
            title="No outdated steps"
            hint="When the AI cannot find a button of a workflow (for example it was renamed), the step appears here."
          />
        ) : (
          <>
            <p className="mb-3 text-sm">
              The AI could not follow these steps. Fix the workflow, then press Mark as fixed.
            </p>
            <ErrorText error={fixed.error} />
            <ul className="flex flex-col gap-3">
              {rows.map((s) => (
                <li key={s.alert_id}>
                  <Panel>
                    <div className="flex flex-wrap gap-4">
                      {s.page_id && s.has_screenshot && (
                        <img
                          src={`${API_URL}/products/${productId}/pages/${s.page_id}/screenshot`}
                          alt={`Page card picture of ${s.page_title ?? 'the page'}`}
                          className="h-28 w-44 rounded-lg border border-ink/10 object-cover object-top"
                        />
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">
                          {s.workflow_name}
                          {s.step_number !== null && `, step ${s.step_number}`}
                        </p>
                        {s.step_text && <p className="text-sm">Button: "{s.step_text}"</p>}
                        {s.page_title && <p className="text-sm">Page: {s.page_title}</p>}
                        <p className="mt-1 text-sm text-[#b83a1c]">{s.reason}</p>
                        <p className="text-sm text-ink/70">
                          Seen {s.times} {s.times === 1 ? 'time' : 'times'}, last{' '}
                          {new Date(s.last_seen).toLocaleDateString()}
                        </p>
                        <div className="mt-2 flex flex-wrap items-center gap-3">
                          <Link
                            className="text-sm underline"
                            to={`/p/${productId}/workflows?workflow=${s.workflow_id}`}
                          >
                            Fix this workflow
                          </Link>
                          {canEditKnowledge(me.role) && (
                            <Button
                              variant="plain"
                              onClick={() => fixed.mutate(s.alert_id)}
                              disabled={fixed.isPending}
                            >
                              Mark as fixed
                            </Button>
                          )}
                        </div>
                      </div>
                    </div>
                  </Panel>
                </li>
              ))}
            </ul>
          </>
        )
      }
    </Loaded>
  );
}

export function Insights() {
  const { productId } = useCtx();
  const [tab, setTab] = useState<Tab>('overview');
  const [start, setStart] = useState(daysAgo(29));
  const [end, setEnd] = useState(daysAgo(0));
  const valid = start <= end;
  const qs = `start=${start}&end=${end}`;
  const range = tab !== 'outdated';
  return (
    <>
      <Title
        text="Insights"
        description="What customers ask, where they get stuck, and time saved."
      />
      <nav aria-label="Insights sections" className="mb-4 flex flex-wrap gap-2">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={tab === key}
            onClick={() => setTab(key)}
            className={`min-h-11 rounded-lg px-4 text-sm font-medium ${
              tab === key
                ? 'bg-primary text-white'
                : 'border border-ink/15 bg-white hover:bg-canvas'
            }`}
          >
            {label}
          </button>
        ))}
      </nav>
      {range && (
        <Panel>
          <div className="flex flex-wrap items-end gap-3">
            <fieldset className="flex flex-wrap gap-2">
              <legend className="mb-1 text-sm font-medium">Period</legend>
              {PRESETS.map((n) => (
                <Button
                  key={n}
                  variant="plain"
                  onClick={() => {
                    setStart(daysAgo(n - 1));
                    setEnd(daysAgo(0));
                  }}
                >
                  Last {n} days
                </Button>
              ))}
            </fieldset>
            <label className="text-sm">
              <span className="mb-1 block font-medium">From</span>
              <input
                type="date"
                value={start}
                max={end}
                onChange={(e) => setStart(e.target.value)}
                className="min-h-11 rounded-lg border border-ink/20 px-3"
              />
            </label>
            <label className="text-sm">
              <span className="mb-1 block font-medium">To</span>
              <input
                type="date"
                value={end}
                min={start}
                onChange={(e) => setEnd(e.target.value)}
                className="min-h-11 rounded-lg border border-ink/20 px-3"
              />
            </label>
          </div>
          {!valid && (
            <p className="mt-2 text-sm text-[#b83a1c]">
              The start day must not be after the end day.
            </p>
          )}
        </Panel>
      )}
      {valid && tab === 'overview' && <OverviewTab productId={productId} qs={qs} />}
      {valid && tab === 'questions' && <QuestionsTab productId={productId} qs={qs} />}
      {valid && tab === 'pages' && <PagesTab productId={productId} qs={qs} />}
      {valid && tab === 'gaps' && <GapsTab productId={productId} qs={qs} />}
      {tab === 'outdated' && <OutdatedTab productId={productId} />}
    </>
  );
}
