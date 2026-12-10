import { describe, expect, it } from 'vitest';

import { asRole, validateJoin } from '@/lib/joinValidation';

const good = { name: 'Ravi', role: 'accountant', consent: true };

describe('validateJoin', () => {
  it('accepts a complete form', () => {
    expect(validateJoin(good, true)).toEqual({});
  });

  it('asks for a name, and ignores spaces', () => {
    expect(validateJoin({ ...good, name: '   ' }, false).name).toMatch(/name/i);
  });

  it('rejects a name that is too long', () => {
    expect(validateJoin({ ...good, name: 'x'.repeat(201) }, false).name).toBeDefined();
  });

  it('asks for a role only when the invite has none', () => {
    expect(validateJoin({ ...good, role: '' }, true).role).toMatch(/role/i);
    expect(validateJoin({ ...good, role: '' }, false).role).toBeUndefined();
    expect(validateJoin({ ...good, role: 'wizard' }, true).role).toBeDefined();
  });

  it('needs the consent box', () => {
    expect(validateJoin({ ...good, consent: false }, false).consent).toMatch(/box/i);
  });

  it('reports every problem at once', () => {
    expect(Object.keys(validateJoin({ name: '', role: '', consent: false }, true)).sort()).toEqual([
      'consent',
      'name',
      'role',
    ]);
  });
});

describe('asRole', () => {
  it('only returns real roles', () => {
    expect(asRole('sales')).toBe('sales');
    expect(asRole('')).toBeUndefined();
    expect(asRole('wizard')).toBeUndefined();
  });
});
