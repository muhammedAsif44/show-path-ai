import { CalendarCheck, LoaderCircle } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useParams } from 'react-router';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  ApiError,
  getBookingPage,
  startBooking,
  verifyBooking,
  type BookingDone,
  type BookingPage,
} from '@/lib/api';
import {
  cleanCode,
  groupSlots,
  localZone,
  longLabel,
  looksLikeEmail,
  sameClock,
  timeLabel,
} from '@/lib/booking';
import { MAX_NAME_LENGTH } from '@/lib/joinValidation';

type Load =
  | { status: 'loading' }
  | { status: 'ready'; page: BookingPage }
  | { status: 'off' }
  | { status: 'error' };

/** The steps after the page loads: pick a time, give name and email, type the code, done. */
type Step =
  | { name: 'pick' }
  | { name: 'details'; slot: string }
  | { name: 'code'; slot: string; bookingId: string; email: string }
  | { name: 'done'; booked: BookingDone; email: string };

function messageFor(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.kind === 'conflict' || error.kind === 'invalid_input') return error.message;
    if (error.kind === 'network')
      return 'We cannot reach Showpath. Check your internet connection and try again.';
  }
  return 'Something went wrong. Please try again.';
}

/** /book/:slug: a public page where a customer picks a time for their walkthrough. */
export function BookPage() {
  const { slug = '' } = useParams();
  const [load, setLoad] = useState<Load>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    getBookingPage(slug)
      .then((page) => !cancelled && setLoad({ status: 'ready', page }))
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === 'not_found') setLoad({ status: 'off' });
        else setLoad({ status: 'error' });
      });
    return () => {
      cancelled = true;
    };
  }, [slug, attempt]);

  const reload = () => {
    setLoad({ status: 'loading' });
    setAttempt((n) => n + 1);
  };

  if (load.status === 'loading') {
    return (
      <Centered>
        <p role="status" className="flex items-center gap-3 text-lg text-muted-foreground">
          <LoaderCircle
            className="size-5 animate-spin motion-reduce:animate-none"
            aria-hidden="true"
          />
          Finding free times
        </p>
      </Centered>
    );
  }
  if (load.status === 'off') {
    return (
      <Centered>
        <h1 className="text-2xl font-semibold">Booking is not open</h1>
        <p className="text-muted-foreground">
          This booking page does not exist or has no free hours yet. Ask the team that sent you the
          link.
        </p>
      </Centered>
    );
  }
  if (load.status === 'error') {
    return (
      <Centered>
        <h1 className="text-2xl font-semibold">We could not load the free times</h1>
        <p role="alert" className="text-muted-foreground">
          Please check your internet connection and try again.
        </p>
        <Button className="h-11 rounded-xl" onClick={reload}>
          Try again
        </Button>
      </Centered>
    );
  }
  return <Booking slug={slug} page={load.page} onReload={reload} />;
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto grid min-h-dvh max-w-md place-items-center px-6 text-center">
      <div className="space-y-4">{children}</div>
    </main>
  );
}

function Booking({
  slug,
  page,
  onReload,
}: {
  slug: string;
  page: BookingPage;
  onReload: () => void;
}) {
  const zone = localZone();
  const [step, setStep] = useState<Step>({ name: 'pick' });
  const heading = useRef<HTMLHeadingElement>(null);

  // Move focus to the step heading, so screen readers hear where they are.
  useEffect(() => {
    if (step.name !== 'pick') heading.current?.focus();
  }, [step.name]);

  return (
    <main className="mx-auto min-h-dvh max-w-2xl px-5 py-10 sm:px-8 sm:py-14">
      <div className="mb-8 flex items-center gap-3">
        <span
          aria-hidden="true"
          className="grid size-9 place-items-center rounded-xl bg-primary text-lg font-semibold text-primary-foreground"
        >
          S
        </span>
        <span className="font-semibold">Showpath</span>
      </div>

      <h1 className="text-3xl font-semibold leading-tight sm:text-4xl">
        Book your {page.product_name} walkthrough
      </h1>
      <p className="mt-3 text-lg text-muted-foreground">
        A {page.slot_minutes}-minute online meeting. Our AI guide shows you the product on your own
        screen.
      </p>

      <div className="mt-8 rounded-[2rem] border bg-card p-6 sm:p-8">
        {step.name === 'pick' && (
          <PickTime page={page} zone={zone} onPick={(slot) => setStep({ name: 'details', slot })} />
        )}
        {step.name === 'details' && (
          <Details
            slug={slug}
            slot={step.slot}
            zone={zone}
            heading={heading}
            onBack={() => setStep({ name: 'pick' })}
            onTaken={onReload}
            onSent={(bookingId, email) =>
              setStep({ name: 'code', slot: step.slot, bookingId, email })
            }
          />
        )}
        {step.name === 'code' && (
          <EnterCode
            slug={slug}
            bookingId={step.bookingId}
            email={step.email}
            heading={heading}
            onStartAgain={onReload}
            onDone={(booked) => setStep({ name: 'done', booked, email: step.email })}
          />
        )}
        {step.name === 'done' && (
          <Done booked={step.booked} email={step.email} zone={zone} heading={heading} />
        )}
      </div>
    </main>
  );
}

function PickTime({
  page,
  zone,
  onPick,
}: {
  page: BookingPage;
  zone: string;
  onPick: (slot: string) => void;
}) {
  const days = useMemo(() => groupSlots(page.slots, zone), [page.slots, zone]);
  const [dayKey, setDayKey] = useState(days[0]?.key ?? '');
  const day = days.find((d) => d.key === dayKey) ?? days[0];

  if (!day) {
    return (
      <div className="space-y-2 text-center">
        <h2 className="text-xl font-semibold">No free times right now</h2>
        <p className="text-muted-foreground">All times are taken. Please check again tomorrow.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold">Pick a day</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Times are in your time zone ({zone}).
          {!sameClock(page.timezone, zone) && ` The team works in ${page.timezone}.`}
        </p>
      </div>
      <div role="group" aria-label="Days" className="flex flex-wrap gap-2">
        {days.map((d) => (
          <Button
            key={d.key}
            type="button"
            variant={d.key === day.key ? 'default' : 'outline'}
            aria-pressed={d.key === day.key}
            onClick={() => setDayKey(d.key)}
            className="h-11 cursor-pointer rounded-xl px-4 text-base"
          >
            {d.label}
          </Button>
        ))}
      </div>
      <div>
        <h3 className="mb-3 font-medium">Free times on {day.label}</h3>
        <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">
          {day.slots.map((slot) => (
            <li key={slot}>
              <Button
                type="button"
                variant="outline"
                onClick={() => onPick(slot)}
                aria-label={`Book ${longLabel(slot, zone)}`}
                className="h-11 w-full cursor-pointer rounded-xl text-base tabular-nums"
              >
                {timeLabel(slot, zone)}
              </Button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Details({
  slug,
  slot,
  zone,
  heading,
  onBack,
  onTaken,
  onSent,
}: {
  slug: string;
  slot: string;
  zone: string;
  heading: React.RefObject<HTMLHeadingElement | null>;
  onBack: () => void;
  onTaken: () => void;
  onSent: (bookingId: string, email: string) => void;
}) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [errors, setErrors] = useState<{ name?: string; email?: string }>({});
  const [sendError, setSendError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (sending) return;
    const found: { name?: string; email?: string } = {};
    if (!name.trim()) found.name = 'Enter your name.';
    if (!looksLikeEmail(email)) found.email = 'Enter an email address like name@company.com.';
    setErrors(found);
    if (found.name || found.email) {
      document.getElementById(found.name ? 'book-name' : 'book-email')?.focus();
      return;
    }
    setSending(true);
    setSendError(null);
    try {
      const bookingId = await startBooking(slug, {
        name: name.trim(),
        email: email.trim(),
        startsAt: slot,
      });
      onSent(bookingId, email.trim());
    } catch (error) {
      setSendError(messageFor(error));
      setSending(false);
    }
  }

  const taken = /not free|taken/i.test(sendError ?? '');

  return (
    <form onSubmit={submit} noValidate aria-labelledby="book-details-title" className="space-y-5">
      <div>
        <h2
          id="book-details-title"
          ref={heading}
          tabIndex={-1}
          className="text-xl font-semibold outline-none"
        >
          Your details
        </h2>
        <p className="mt-1 text-muted-foreground">
          {longLabel(slot, zone)}.{' '}
          <button
            type="button"
            onClick={onBack}
            className="cursor-pointer font-medium text-primary underline"
          >
            Change time
          </button>
        </p>
      </div>

      <Field id="book-name" label="Your name" error={errors.name}>
        <Input
          id="book-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={MAX_NAME_LENGTH}
          autoComplete="name"
          aria-invalid={Boolean(errors.name)}
          aria-describedby={errors.name ? 'book-name-error' : undefined}
          className="h-11 rounded-xl bg-card px-3.5 text-base"
        />
      </Field>
      <Field
        id="book-email"
        label="Work email"
        hint="We send a 6-digit code here to check it is you."
        error={errors.email}
      >
        <Input
          id="book-email"
          type="email"
          inputMode="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="email"
          aria-invalid={Boolean(errors.email)}
          aria-describedby={errors.email ? 'book-email-error' : 'book-email-hint'}
          className="h-11 rounded-xl bg-card px-3.5 text-base"
        />
      </Field>

      {sendError && (
        <div role="alert" className="space-y-2 rounded-xl bg-destructive px-4 py-3 text-white">
          <p className="text-sm font-medium">{sendError}</p>
          {taken && (
            <button
              type="button"
              onClick={onTaken}
              className="cursor-pointer text-sm font-semibold underline"
            >
              See free times again
            </button>
          )}
        </div>
      )}

      <Button
        type="submit"
        size="lg"
        disabled={sending}
        className="h-12 w-full rounded-xl text-base"
      >
        {sending ? (
          <>
            <LoaderCircle className="animate-spin motion-reduce:animate-none" aria-hidden="true" />{' '}
            Sending code
          </>
        ) : (
          'Send me a code'
        )}
      </Button>
    </form>
  );
}

function EnterCode({
  slug,
  bookingId,
  email,
  heading,
  onStartAgain,
  onDone,
}: {
  slug: string;
  bookingId: string;
  email: string;
  heading: React.RefObject<HTMLHeadingElement | null>;
  onStartAgain: () => void;
  onDone: (booked: BookingDone) => void;
}) {
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (checking) return;
    if (code.length !== 6) {
      setError('Enter the 6 digits from the email.');
      document.getElementById('book-code')?.focus();
      return;
    }
    setChecking(true);
    setError(null);
    try {
      onDone(await verifyBooking(slug, bookingId, code));
    } catch (failure) {
      setError(messageFor(failure));
      setChecking(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-labelledby="book-code-title" className="space-y-5">
      <div>
        <h2
          id="book-code-title"
          ref={heading}
          tabIndex={-1}
          className="text-xl font-semibold outline-none"
        >
          Check your email
        </h2>
        <p className="mt-1 text-muted-foreground">
          We sent a 6-digit code to <span className="font-medium text-foreground">{email}</span>. It
          works for 15 minutes.
        </p>
      </div>

      <Field id="book-code" label="Code" error={error ?? undefined}>
        <Input
          id="book-code"
          value={code}
          onChange={(e) => setCode(cleanCode(e.target.value))}
          inputMode="numeric"
          autoComplete="one-time-code"
          aria-invalid={Boolean(error)}
          aria-describedby={error ? 'book-code-error' : undefined}
          className="h-12 max-w-48 rounded-xl bg-card px-3.5 text-center text-2xl tracking-[0.4em] tabular-nums"
        />
      </Field>

      <Button
        type="submit"
        size="lg"
        disabled={checking}
        className="h-12 w-full rounded-xl text-base"
      >
        {checking ? (
          <>
            <LoaderCircle className="animate-spin motion-reduce:animate-none" aria-hidden="true" />{' '}
            Checking
          </>
        ) : (
          'Confirm booking'
        )}
      </Button>
      <p className="text-center text-sm text-muted-foreground">
        No email? Check spam, or{' '}
        <button
          type="button"
          onClick={onStartAgain}
          className="cursor-pointer font-medium text-primary underline"
        >
          start again
        </button>
        .
      </p>
    </form>
  );
}

function Done({
  booked,
  email,
  zone,
  heading,
}: {
  booked: BookingDone;
  email: string;
  zone: string;
  heading: React.RefObject<HTMLHeadingElement | null>;
}) {
  return (
    <div className="space-y-4 text-center">
      <CalendarCheck className="mx-auto size-10 text-mint-text" aria-hidden="true" />
      <h2 ref={heading} tabIndex={-1} className="text-2xl font-semibold outline-none">
        You are booked
      </h2>
      <p className="text-lg">{longLabel(booked.starts_at, zone)}</p>
      <p className="text-muted-foreground">
        We emailed the meeting link and a calendar invite to{' '}
        <span className="font-medium text-foreground">{email}</span>. We will also send a reminder
        before the meeting.
      </p>
      <p className="text-sm text-muted-foreground">
        The link opens a few minutes before the start. Join from a laptop or desktop computer.
      </p>
    </div>
  );
}

function Field({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  error?: string | undefined;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id} className="text-base font-medium">
        {label}
      </Label>
      {children}
      {hint && !error && (
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-sm font-medium text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
