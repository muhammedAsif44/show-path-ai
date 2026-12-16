/** The small building blocks every page uses. */
import {
  useId,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react';

const control =
  'w-full rounded-lg border border-ink/25 bg-white px-3 text-sm disabled:bg-ink/5 focus-visible:outline-2 focus-visible:outline-primary';

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'plain' | 'danger' }) {
  const look = {
    primary: 'bg-primary text-white hover:bg-primary/90',
    plain: 'border border-ink/25 bg-white hover:bg-ink/5',
    danger: 'border border-[#b83a1c]/40 bg-white text-[#b83a1c] hover:bg-coral/10',
  }[variant];
  return (
    <button
      type="button"
      className={`min-h-11 cursor-pointer rounded-lg px-4 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:cursor-not-allowed disabled:opacity-50 ${look} ${className}`}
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
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children(id)}
      {hint && <p className="text-xs text-ink/70">{hint}</p>}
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
    {(id) => <textarea id={id} rows={3} className={`${control} py-2`} {...props} />}
  </Labelled>
);

export const Select = ({
  label,
  hint,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & Extra) => (
  <Labelled label={label} hint={hint}>
    {(id) => <select id={id} className={`${control} min-h-11`} {...props} />}
  </Labelled>
);

export function Title({ text, children }: { text: string; children?: ReactNode }) {
  return (
    <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-2xl font-semibold">{text}</h1>
      {children}
    </header>
  );
}

export const Panel = ({ children }: { children: ReactNode }) => (
  <section className="mb-4 rounded-xl border border-ink/10 bg-white p-5">{children}</section>
);

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : String(error);
  return (
    <p role="alert" className="rounded-lg bg-coral/10 px-3 py-2 text-sm text-[#b83a1c]">
      {message}
    </p>
  );
}

export const Saved = ({ show }: { show: boolean }) => (
  <p role="status" className="text-sm text-[#0b6e55]">
    {show ? 'Saved' : ''}
  </p>
);

export const Empty = ({ title, hint }: { title: string; hint: string }) => (
  <div className="rounded-xl border border-dashed border-ink/25 p-8 text-center">
    <p className="font-medium">{title}</p>
    <p className="text-sm text-ink/70">{hint}</p>
  </div>
);

/** Shows "loading" or the error until the data is there. */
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
    <p role="status" className="text-sm text-ink/70">
      Loading…
    </p>
  );
}
