import { LoaderCircle } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { VoiceRings } from '@/components/VoiceRings';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { NativeSelect } from '@/components/ui/native-select';
import {
  ApiError,
  createMeeting,
  lookupInvite,
  ROLES,
  type InviteInfo,
  type RoleOption,
  type Language,
} from '@/lib/api';
import {
  asRole,
  MAX_NAME_LENGTH,
  validateJoin,
  type JoinErrors,
  type JoinField,
} from '@/lib/joinValidation';
import { longLabel } from '@/lib/booking';
import { saveMeeting } from '@/lib/session';

type Lookup =
  | { status: 'loading' }
  | { status: 'ready'; info: InviteInfo }
  | { status: 'invalid' }
  | { status: 'error'; message: string };

const ROLE_LABELS = {
  accountant: 'Accountant',
  sales: 'Sales',
  admin: 'Admin',
  other: 'Other',
} as const;

/** The product's own roles (from the admin panel), plus "Not sure". Old fixed list if none. */
function roleOptions(info: InviteInfo): RoleOption[] {
  if (info.roles.length === 0) return ROLES.map((key) => ({ key, name: ROLE_LABELS[key] }));
  return [...info.roles, { key: 'other', name: 'Not sure' }];
}
const LANGUAGE_LABELS: Record<Language, string> = {
  en: 'English',
  ml: 'Malayalam (മലയാളം)',
  hi: 'Hindi (हिन्दी)',
};

function messageFor(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.kind === 'network')
      return 'We cannot reach Showpath. Check your internet connection and try again.';
    if (error.kind === 'server')
      return 'We could not start the meeting. Please try again in a moment.';
  }
  return 'Something went wrong. Please try again.';
}

/** /join/:code: the page behind the link in the customer's invite email. */
export function JoinPage() {
  const { code = '' } = useParams();
  const [lookup, setLookup] = useState<Lookup>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    lookupInvite(code)
      .then((info) => !cancelled && setLookup({ status: 'ready', info }))
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === 'invite_invalid')
          setLookup({ status: 'invalid' });
        else setLookup({ status: 'error', message: messageFor(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [code, attempt]);

  if (lookup.status === 'loading') {
    return (
      <Centered>
        <p role="status" className="flex items-center gap-3 text-lg text-muted-foreground">
          <LoaderCircle
            className="size-5 animate-spin motion-reduce:animate-none"
            aria-hidden="true"
          />
          Opening your invite
        </p>
      </Centered>
    );
  }

  if (lookup.status === 'invalid') {
    return (
      <Centered>
        <h1 className="text-2xl font-semibold">This invite link does not work</h1>
        <p className="text-muted-foreground">
          It may have expired, or part of the link is missing. Ask the person who invited you to
          send a new one.
        </p>
      </Centered>
    );
  }

  if (lookup.status === 'error') {
    return (
      <Centered>
        <h1 className="text-2xl font-semibold">We could not open your invite</h1>
        <p role="alert" className="text-muted-foreground">
          {lookup.message}
        </p>
        <Button
          className="rounded-xl"
          onClick={() => {
            setLookup({ status: 'loading' });
            setAttempt((n) => n + 1);
          }}
        >
          Try again
        </Button>
      </Centered>
    );
  }

  return (
    <JoinForm code={code} info={lookup.info} onInvalid={() => setLookup({ status: 'invalid' })} />
  );
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto grid min-h-dvh max-w-md place-items-center px-6 text-center">
      <div className="space-y-4">{children}</div>
    </main>
  );
}

function JoinForm({
  code,
  info,
  onInvalid,
}: {
  code: string;
  info: InviteInfo;
  onInvalid: () => void;
}) {
  const navigate = useNavigate();
  const [name, setName] = useState(info.customer_name);
  const [language, setLanguage] = useState<Language>(info.language ?? 'en');
  const [role, setRole] = useState('');
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<JoinErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const firstName = info.customer_name.trim().split(/\s+/)[0] ?? '';
  // A booked meeting: the link only works from opens_at. Checked once, when the form opens.
  const [opensLater] = useState(
    () => info.opens_at !== null && new Date(info.opens_at).getTime() > Date.now(),
  );

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;

    const allowed = roleOptions(info).map((r) => r.key);
    const found = validateJoin({ name, role, consent }, info.needs_role, allowed);
    setErrors(found);
    const firstBad = (['name', 'role', 'consent'] as JoinField[]).find((f) => found[f]);
    if (firstBad) {
      document.getElementById(`join-${firstBad}`)?.focus();
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    try {
      const meeting = await createMeeting(code, {
        customerName: name.trim(),
        language,
        ...(info.needs_role ? { role: asRole(role, allowed) } : {}),
      });
      saveMeeting({
        meetingId: meeting.meeting_id,
        livekitUrl: meeting.livekit_url,
        token: meeting.token,
        customerName: name.trim(),
        productName: info.product_name,
        mode: meeting.mode,
        presenterName: meeting.presenter_name,
      });
      void navigate(`/m/${meeting.meeting_id}`);
    } catch (error) {
      if (error instanceof ApiError && error.kind === 'invite_invalid') onInvalid();
      else if (error instanceof ApiError && error.kind === 'conflict' && info.opens_at)
        setSubmitError(`This link opens at ${longLabel(info.opens_at)}. Please come back then.`);
      else setSubmitError(messageFor(error));
      setSubmitting(false);
    }
  }

  return (
    <main className="min-h-dvh">
      <p className="grid min-h-dvh place-items-center p-8 text-center text-lg lg:hidden">
        Please open this link on a laptop or desktop computer. Screen sharing does not work on
        phones.
      </p>

      <div className="mx-auto hidden min-h-dvh max-w-6xl grid-cols-[1fr_28rem] items-center gap-16 px-10 lg:grid">
        <section aria-labelledby="join-title">
          <div className="mb-10 flex items-center gap-3">
            <span
              aria-hidden="true"
              className="grid size-9 place-items-center rounded-xl bg-primary text-lg font-semibold text-primary-foreground"
            >
              S
            </span>
            <span className="font-semibold">Showpath</span>
          </div>
          <h1 id="join-title" className="max-w-[16ch] text-5xl font-semibold leading-tight">
            Hi {firstName}. {info.presenter_name} will walk you through {info.product_name}.
          </h1>
          <Link to="/check" className="mt-4 inline-block font-medium text-primary underline">
            Check my laptop first
          </Link>
          <div className="mt-10 flex items-center gap-10">
            <div className="shrink-0 rounded-[2rem] bg-stage p-5">
              <VoiceRings state="listening" className="w-40" />
            </div>
            <div className="max-w-[40ch] space-y-3 text-lg text-muted-foreground">
              <p>
                You share your {info.product_name} tab. {info.presenter_name} talks you through it
                and points at what to click.
              </p>
              <p>{info.presenter_name} never clicks or types for you.</p>
            </div>
          </div>
        </section>

        <form
          onSubmit={submit}
          noValidate
          aria-label="Join the meeting"
          className="space-y-5 rounded-[2rem] border bg-card p-8"
        >
          <h2 className="text-xl font-semibold">Check your details</h2>

          <Field id="join-name" label="Your name" error={errors.name}>
            <Input
              id="join-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={MAX_NAME_LENGTH}
              autoComplete="name"
              aria-invalid={Boolean(errors.name)}
              aria-describedby={errors.name ? 'join-name-error' : undefined}
              className="h-11 rounded-xl bg-card px-3.5 text-base"
            />
          </Field>

          <Field id="join-language" label="Language">
            <NativeSelect
              id="join-language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as Language)}
            >
              {(Object.keys(LANGUAGE_LABELS) as Language[]).map((l) => (
                <option key={l} value={l}>
                  {LANGUAGE_LABELS[l]}
                </option>
              ))}
            </NativeSelect>
          </Field>

          {info.needs_role && (
            <Field id="join-role" label="Your role" error={errors.role}>
              <NativeSelect
                id="join-role"
                value={role}
                onChange={(e) => setRole(e.target.value)}
                aria-invalid={Boolean(errors.role)}
                aria-describedby={errors.role ? 'join-role-error' : undefined}
              >
                <option value="">Choose your role</option>
                {roleOptions(info).map((r) => (
                  <option key={r.key} value={r.key}>
                    {r.name}
                  </option>
                ))}
              </NativeSelect>
            </Field>
          )}

          <div>
            <div className="flex items-start gap-3">
              <Checkbox
                id="join-consent"
                checked={consent}
                onCheckedChange={(v) => setConsent(v === true)}
                aria-invalid={Boolean(errors.consent)}
                aria-describedby={errors.consent ? 'join-consent-error' : undefined}
                className="mt-1 size-5"
              />
              <Label htmlFor="join-consent" className="text-base font-normal leading-snug">
                {info.mode === 'teach'
                  ? 'This is a teach session. My words, clicks and screenshots of the pages will be saved. I will use demo data only.'
                  : `I understand ${info.presenter_name} will see the screen I share. Nothing is recorded.`}
              </Label>
            </div>
            {errors.consent && <ErrorText id="join-consent-error">{errors.consent}</ErrorText>}
          </div>

          {opensLater && info.opens_at && (
            <p className="rounded-xl bg-violet-tint px-4 py-3 text-sm font-medium">
              Your meeting is booked. You can join from {longLabel(info.opens_at)}.
            </p>
          )}

          {submitError && (
            <p
              role="alert"
              className="rounded-xl bg-destructive px-4 py-3 text-sm font-medium text-white"
            >
              {submitError}
            </p>
          )}

          <Button
            type="submit"
            size="lg"
            disabled={submitting}
            className="h-12 w-full rounded-xl text-base"
          >
            {submitting ? (
              <>
                <LoaderCircle
                  className="animate-spin motion-reduce:animate-none"
                  aria-hidden="true"
                />{' '}
                Joining
              </>
            ) : (
              'Join meeting'
            )}
          </Button>
        </form>
      </div>
    </main>
  );
}

function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string | undefined;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id} className="text-base font-medium">
        {label}
      </Label>
      {children}
      {error && <ErrorText id={`${id}-error`}>{error}</ErrorText>}
    </div>
  );
}

function ErrorText({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <p id={id} role="alert" className="mt-2 text-sm font-medium text-destructive">
      {children}
    </p>
  );
}
