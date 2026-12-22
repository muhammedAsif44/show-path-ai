/** The small building blocks every page uses. Radix gives the dialog its keyboard and focus rules. */
import { AlertCircle, CheckCircle2, ChevronDown, Inbox, type LucideIcon } from 'lucide-react';
import { AlertDialog } from 'radix-ui';
import {
  useId,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react';

import { cn } from '@/lib/cn';

const control =
  'w-full rounded-lg border border-field/70 bg-white px-3 text-sm text-ink transition-colors placeholder:text-muted/80 hover:border-field focus-visible:border-primary focus-visible:ring-3 focus-visible:ring-primary/20 focus-visible:outline-none disabled:bg-canvas disabled:text-muted motion-reduce:transition-none';

type Variant = 'primary' | 'plain' | 'ghost' | 'danger';
const looks: Record<Variant, string> = {
  primary:
    'bg-primary text-white shadow-[0_1px_2px_rgb(20_18_43/0.18),inset_0_1px_0_rgb(255_255_255/0.14)] hover:bg-primary-strong',
  plain: 'border border-line bg-white text-ink hover:border-field/60 hover:bg-canvas',
  ghost: 'text-ink hover:bg-ink/5',
  danger: 'border border-coral-text/30 bg-white text-coral-text hover:bg-coral/10',
};
const sizes = { md: 'min-h-11 px-4', sm: 'min-h-9 px-3' } as const;

export function Button({
  variant = 'primary',
  size = 'md',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: keyof typeof sizes }) {
  return (
    <button
      type="button"
      className={cn(
        'inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg text-sm font-medium transition-[background-color,border-color,color] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none [&_svg]:size-4 [&_svg]:shrink-0',
        sizes[size],
        looks[variant],
        className,
      )}
      {...props}
    />
  );
}

function Labelled({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-ink">
        {label}
      </label>
      {children(id)}
      {hint && <p className="text-xs leading-relaxed text-muted">{hint}</p>}
    </div>
  );
}

type Extra = { label: string; hint?: string };

export const Input = ({ label, hint, ...props }: InputHTMLAttributes<HTMLInputElement> & Extra) => (
  <Labelled label={label} hint={hint}>
    {(id) => <input id={id} className={`${control} min-h-11`} {...props} />}
  </Labelled>
);

export const Textarea = ({
  label,
  hint,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & Extra) => (
  <Labelled label={label} hint={hint}>
    {(id) => (
      <textarea id={id} rows={3} className={`${control} py-2.5 leading-relaxed`} {...props} />
    )}
  </Labelled>
);

/** A native select (keeps phone pickers and keyboard search), styled to match. */
export const Select = ({
  label,
  hint,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & Extra) => (
  <Labelled label={label} hint={hint}>
    {(id) => (
      <div className="relative">
        <select
          id={id}
          className={`${control} min-h-11 cursor-pointer appearance-none pr-10`}
          {...props}
        />
        <ChevronDown
          aria-hidden
          className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted"
        />
      </div>
    )}
  </Labelled>
);

/** Page header: the page name, one line on what it is for, and the main action on the right. */
export function Title({
  text,
  description,
  children,
}: {
  text: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3 border-b border-line pb-5">
      <div className="max-w-2xl min-w-0">
        <h1 className="text-[1.625rem] leading-tight font-semibold tracking-[-0.01em]">{text}</h1>
        {description && <p className="mt-1.5 text-sm text-muted">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  );
}

export const Panel = ({ title, children }: { title?: string; children: ReactNode }) => (
  <section className="mb-5 rounded-2xl border border-line bg-surface p-5 md:p-6">
    {title && <h2 className="mb-4 text-base font-semibold">{title}</h2>}
    {children}
  </section>
);

const tones = {
  neutral: 'bg-ink/6 text-ink',
  primary: 'bg-primary-soft text-primary-strong',
  success: 'bg-mint/12 text-mint-text',
  warning: 'bg-amber-soft text-amber-text',
  danger: 'bg-coral/12 text-coral-text',
} as const;

export const Badge = ({ tone, children }: { tone: keyof typeof tones; children: ReactNode }) => (
  <span
    className={cn(
      'inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap',
      tones[tone],
    )}
  >
    {children}
  </span>
);

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : String(error);
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-lg bg-coral/10 px-3 py-2 text-sm text-coral-text"
    >
      <AlertCircle aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>{message}</span>
    </p>
  );
}

export const Saved = ({ show }: { show: boolean }) => (
  <p role="status" className="inline-flex items-center gap-1.5 text-sm font-medium text-mint-text">
    {show && <CheckCircle2 aria-hidden className="size-4" />}
    {show ? 'Saved' : ''}
  </p>
);

export function Empty({
  title,
  hint,
  icon: Icon = Inbox,
  children,
}: {
  title: string;
  hint: string;
  icon?: LucideIcon;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-field/50 bg-surface/60 px-6 py-10 text-center">
      <span className="mb-3 grid size-11 place-items-center rounded-full bg-primary-soft text-primary">
        <Icon aria-hidden className="size-5" />
      </span>
      <p className="font-medium">{title}</p>
      <p className="mt-1 max-w-sm text-sm text-muted">{hint}</p>
      {children && <div className="mt-4">{children}</div>}
    </div>
  );
}

/** A delete (or other risky) button that asks first. Cancel and Escape do nothing. */
export function ConfirmButton({
  label,
  title,
  description,
  confirmLabel = 'Delete',
  onConfirm,
  disabled,
  ariaLabel,
  className,
}: {
  label: string;
  title: string;
  description: string;
  confirmLabel?: string;
  onConfirm: () => void;
  disabled?: boolean;
  ariaLabel?: string;
  className?: string;
}) {
  return (
    <AlertDialog.Root>
      <AlertDialog.Trigger asChild>
        <Button variant="danger" disabled={disabled} aria-label={ariaLabel} className={className}>
          {label}
        </Button>
      </AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-40 bg-ink/40 data-[state=open]:animate-fade-in motion-reduce:animate-none" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 w-[min(28rem,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-2xl bg-surface p-6 shadow-pop focus:outline-none data-[state=open]:animate-pop-in motion-reduce:animate-none">
          <AlertDialog.Title className="text-lg leading-snug font-semibold">
            {title}
          </AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-sm text-muted">
            {description}
          </AlertDialog.Description>
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <Button variant="plain">Cancel</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button className="bg-coral-text shadow-none hover:bg-[#9a2f15]" onClick={onConfirm}>
                {confirmLabel}
              </Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}

/** Shows grey placeholder lines (or the error) until the data is there. */
export function Loaded<T>({
  query,
  children,
}: {
  query: { data: T | undefined; error: unknown; refetch: () => unknown };
  children: (data: T) => ReactNode;
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.error)
    return (
      <div className="flex flex-col items-start gap-2">
        <ErrorText error={query.error} />
        <Button variant="plain" onClick={() => query.refetch()}>
          Try again
        </Button>
      </div>
    );
  return (
    <div role="status" className="flex flex-col gap-3 py-2">
      <span className="sr-only">Loading…</span>
      {['w-11/12', 'w-8/12', 'w-5/12'].map((w) => (
        <div
          key={w}
          aria-hidden
          className={`h-4 ${w} animate-pulse rounded-md bg-ink/8 motion-reduce:animate-none`}
        />
      ))}
    </div>
  );
}
