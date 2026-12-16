import { MeetToHelperSchema, ProductDomainSchema } from '@showpath/protocol';
import { describe, expect, it } from 'vitest';

import { hostOf, patternForDomain } from '../src/shared/domain';
import { isAllowedSender, urlMatchesDomain } from '../src/shared/match';
import { safeUrl } from '../src/content/url';

describe('product domain', () => {
  it('builds exactly one site pattern', () => {
    expect(patternForDomain('app.orvynpms.com')).toBe('https://app.orvynpms.com/*');
    expect(patternForDomain('APP.Example.com:8443')).toBe('https://app.example.com/*');
    expect(patternForDomain('localhost:3000')).toBe('http://localhost/*');
  });

  it.each(['*', '*.example.com', 'https://example.com', 'example.com/path', '<all_urls>', '', 'a b.com', '-bad.com'])(
    'refuses %j (never "all websites")',
    (bad) => {
      expect(ProductDomainSchema.safeParse(bad).success).toBe(false);
      expect(patternForDomain(bad)).toBeNull();
      expect(hostOf(bad)).toBeNull();
    },
  );

  it('matches a url to the domain, including the port when one is given', () => {
    expect(urlMatchesDomain('https://app.example.com/x', 'app.example.com')).toBe(true);
    expect(urlMatchesDomain('https://evil.example.com/x', 'app.example.com')).toBe(false);
    expect(urlMatchesDomain('http://localhost:5180/a', 'localhost:5180')).toBe(true);
    expect(urlMatchesDomain('http://localhost:3000/a', 'localhost:5180')).toBe(false);
    expect(urlMatchesDomain(undefined, 'localhost')).toBe(false);
  });
});

describe('who may talk to the extension', () => {
  const patterns = ['https://meet.showpath.com/*', 'http://localhost:5173/*'];
  it('accepts only the listed meeting pages', () => {
    expect(isAllowedSender('https://meet.showpath.com/m/123', patterns)).toBe(true);
    expect(isAllowedSender('http://localhost:5173/m/1', patterns)).toBe(true);
    expect(isAllowedSender('http://localhost:9999/', patterns)).toBe(false);
    expect(isAllowedSender('https://meet.showpath.com.evil.io/', patterns)).toBe(false);
    expect(isAllowedSender('http://meet.showpath.com/', patterns)).toBe(false);
    expect(isAllowedSender(undefined, patterns)).toBe(false);
  });
  it('never accepts a wildcard host pattern', () => {
    expect(isAllowedSender('https://anything.com/', ['https://*/*'])).toBe(false);
  });
});

describe('bridge messages from the meeting page', () => {
  const id = '6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b301';
  it('accepts hello, end, ping', () => {
    expect(MeetToHelperSchema.safeParse({ kind: 'hello', meeting_id: id, product_domain: 'localhost:3000' }).success).toBe(true);
    expect(MeetToHelperSchema.safeParse({ kind: 'end' }).success).toBe(true);
    expect(MeetToHelperSchema.safeParse({ kind: 'ping' }).success).toBe(true);
  });
  it('rejects a bad domain, a bad meeting id, unknown kinds and fake arrows', () => {
    expect(MeetToHelperSchema.safeParse({ kind: 'hello', meeting_id: id, product_domain: '*' }).success).toBe(false);
    expect(MeetToHelperSchema.safeParse({ kind: 'hello', meeting_id: 'x', product_domain: 'a.com' }).success).toBe(false);
    expect(MeetToHelperSchema.safeParse({ kind: 'run', code: 'alert(1)' }).success).toBe(false);
    expect(MeetToHelperSchema.safeParse({ kind: 'arrow', message: { type: 'arrow.show' } }).success).toBe(false);
  });
});

describe('safeUrl', () => {
  it('drops query strings and plain hashes but keeps route-like hashes', () => {
    expect(safeUrl('https://a.com/inv/1?token=SECRET#x')).toBe('https://a.com/inv/1');
    expect(safeUrl('https://a.com/app#/invoices?token=SECRET')).toBe('https://a.com/app#/invoices');
  });
});
