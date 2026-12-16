/** Zod rules for the forms. The server checks everything again. */
import { z } from 'zod';

const required = z.string().trim().min(1, 'Required');

export const loginForm = z.object({
  email: z.email('Enter a valid email'),
  password: z.string().min(1, 'Enter your password'),
});

export const acceptForm = z.object({
  name: required,
  password: z.string().min(10, 'At least 10 characters'),
});

export const productForm = z.object({
  name: required,
  slug: z.string().regex(/^[a-z0-9][a-z0-9-]{1,59}$/, 'Small letters, numbers and "-" only'),
  domains: z.array(z.string()),
});

export const pageForm = z.object({
  title: required,
  url_pattern: required,
  elements: z.array(z.object({ name: required, role: required })),
});

export const workflowForm = z.object({
  name: required,
  steps: z
    .array(
      z.object({
        page_id: z.string().min(1, 'Choose a page'),
        target: z.object({ text: z.string().min(1, 'Choose a button') }),
        narration: z.object({ en: z.string().trim().min(1, 'Write what the AI says (English)') }),
      }),
    )
    .min(1, 'Add at least one step'),
});

/** The first problem in plain words, or null if the values are fine. */
export function problem(schema: z.ZodType, value: unknown): string | null {
  const result = schema.safeParse(value);
  if (result.success) return null;
  const issue = result.error.issues[0];
  const where = issue?.path
    .map((p) => (typeof p === 'number' ? `${p + 1}` : String(p)))
    .join(' ')
    .replaceAll('_', ' ');
  return where ? `${where}: ${issue?.message}` : (issue?.message ?? 'Check the form');
}

export const lines = (text: string): string[] =>
  text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean);
