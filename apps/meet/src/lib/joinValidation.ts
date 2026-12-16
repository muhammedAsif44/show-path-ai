/** Rules for the join form. A plain function, so it is easy to test. Messages say how to fix the problem. */
import { ROLES, type Role } from '@/lib/api';

export interface JoinFormValues {
  name: string;
  role: string; // '' until chosen
  consent: boolean;
}

export type JoinField = 'name' | 'role' | 'consent';
export type JoinErrors = Partial<Record<JoinField, string>>;

export const MAX_NAME_LENGTH = 200;

export function validateJoin(
  values: JoinFormValues,
  needsRole: boolean,
  allowed: readonly string[] = ROLES,
): JoinErrors {
  const errors: JoinErrors = {};
  const name = values.name.trim();
  if (!name) errors.name = 'Enter your name so Maya knows what to call you.';
  else if (name.length > MAX_NAME_LENGTH)
    errors.name = `Use ${MAX_NAME_LENGTH} characters or fewer.`;

  if (needsRole && !allowed.includes(values.role)) {
    errors.role = 'Choose your role so Maya can show you the right things.';
  }
  if (!values.consent) errors.consent = 'Tick the box to continue.';
  return errors;
}

export function asRole(value: string, allowed: readonly string[] = ROLES): Role | undefined {
  return allowed.includes(value) ? value : undefined;
}
